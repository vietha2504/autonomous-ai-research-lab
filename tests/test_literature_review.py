"""Behavior tests for the Crossref-backed literature review workflow."""

import json
import tempfile
import unittest

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx

import main
from literature_search import CrossrefClient, CrossrefSearchError
from agents import LiteratureReviewAgent
from providers.base import ProviderResponse
from state_store import StateStore


class CrossrefClientTests(unittest.TestCase):
    def test_search_normalizes_realistic_crossref_response(self):
        response = Mock()
        response.json.return_value = {
            "message": {
                "total-results": 2,
                "items": [
                    {
                        "DOI": "10.1234/lecturers.1",
                        "title": ["Generative AI and lecturer work"],
                        "author": [{"given": "Alex", "family": "Researcher"}],
                        "published-print": {"date-parts": [[2024, 2]]},
                        "publisher": "Example Academic Press",
                        "URL": "https://api.crossref.org/works/10.1234/lecturers.1",
                        "abstract": "<jats:p>Interview study findings.</jats:p>",
                    },
                    {"title": ["A record without an abstract"]},
                ],
            }
        }

        with patch("literature_search.httpx.get", return_value=response) as get:
            result = CrossrefClient().search("lecturers and generative AI", rows=2)

        get.assert_called_once()
        self.assertEqual(
            get.call_args.kwargs["params"]["query.bibliographic"],
            "lecturers and generative AI",
        )
        self.assertEqual(result["provider"], "Crossref REST API")
        self.assertEqual(result["total_results_reported"], 2)
        self.assertEqual(result["records"][0]["authors"], ["Alex Researcher"])
        self.assertEqual(result["records"][0]["year"], 2024)
        self.assertEqual(result["records"][0]["evidence_basis"], "abstract")
        self.assertEqual(result["records"][0]["evidence_access_level"], "abstract_level")
        self.assertFalse(result["records"][0]["full_text_accessed"])
        self.assertFalse(result["records"][0]["full_text_reviewed"])
        self.assertEqual(result["records"][0]["abstract"], "Interview study findings.")
        self.assertEqual(result["records"][1]["evidence_basis"], "metadata_only")
        self.assertEqual(result["records"][1]["evidence_access_level"], "metadata_only")
        self.assertIsNone(result["records"][1]["doi"])
        self.assertIsNone(result["records"][1]["year"])
        self.assertEqual(result["records"][1]["authors"], [])
        self.assertNotEqual(result["records"][0]["source_id"], result["records"][1]["source_id"])

    def test_network_failure_is_reported(self):
        with patch(
            "literature_search.httpx.get",
            side_effect=httpx.ConnectError("unavailable"),
        ):
            with self.assertRaisesRegex(CrossrefSearchError, "network request failed"):
                CrossrefClient().search("test question")

    def test_timeout_is_reported(self):
        with patch(
            "literature_search.httpx.get",
            side_effect=httpx.ReadTimeout("timed out"),
        ):
            with self.assertRaisesRegex(CrossrefSearchError, "timed out"):
                CrossrefClient().search("test question")

    def test_empty_search_results_are_returned_as_empty(self):
        response = Mock()
        response.json.return_value = {"message": {"total-results": 0, "items": []}}
        with patch("literature_search.httpx.get", return_value=response):
            result = CrossrefClient().search("question with no matches")
        self.assertEqual(result["records"], [])
        self.assertEqual(result["total_results_reported"], 0)

    def test_invalid_crossref_response_is_reported(self):
        response = Mock()
        response.json.return_value = {"message": {"total-results": 1}}
        with patch("literature_search.httpx.get", return_value=response):
            with self.assertRaisesRegex(CrossrefSearchError, "no works list"):
                CrossrefClient().search("question")


class LiteratureReviewWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.projects_dir = Path(self.temp_dir.name) / "projects"
        self.projects_dir.mkdir()
        self.project_id = "lecturer_study"
        self.project_dir = self.projects_dir / self.project_id
        self.project_dir.mkdir()
        self.project_root_patch = patch.object(main, "PROJECTS_DIR", self.projects_dir)
        self.project_root_patch.start()
        self.addCleanup(self.project_root_patch.stop)

    @staticmethod
    def make_search_result():
        return {
            "research_question": "How does generative AI affect university lecturers?",
            "search_query": "How does generative AI affect university lecturers?",
            "searched_at": "2026-12-06T00:00:00+00:00",
            "provider": "Crossref REST API",
            "endpoint": "https://api.crossref.org/works",
            "requested_rows": 5,
            "total_results_reported": 1,
            "records": [{
                "source_id": "crossref:abc123",
                "provider": "Crossref REST API",
                "title": "Generative AI and academic work",
                "authors": ["A. Researcher"],
                "year": 2025,
                "doi": "10.1234/example",
                "url": "https://api.crossref.org/works/10.1234/example",
                "publisher": "Example Press",
                "abstract": "An abstract about academic work.",
                "evidence_basis": "abstract",
                "full_text_read": False,
                "source_type": "journal-article",
            }],
        }

    def test_end_to_end_persists_sources_analysis_critic_and_retrievable_state(self):
        crossref = Mock(search=Mock(return_value=self.make_search_result()))
        analysis = {
            "evidence_map": [{
                "text": "The abstract examines academic work.",
                "source_ids": ["crossref:abc123"],
                "evidence_basis": "abstract",
            }],
            "themes": [],
            "theoretical_frameworks": [],
            "methods": [],
            "findings": [],
            "limitations": [],
            "research_gaps": [],
            "literature_establishes": [],
            "evidence_suggests": [],
            "remains_uncertain": [],
            "further_investigation": [],
            "insufficient_information": [],
            "full_text_status": "No full text was retrieved or read.",
        }
        ai_client = Mock()
        ai_client.generate.side_effect = [
            ProviderResponse(json.dumps(analysis), "gemini", "test-model"),
            ProviderResponse("Critique: claims should be checked by a human.", "gemini", "test-model"),
        ]
        output = []

        with (
            patch.object(main, "settings", SimpleNamespace(google_api_key="configured")),
            patch("main.GeminiProvider", return_value=Mock()),
            patch("main.AIClient", return_value=ai_client),
            patch("sys.stdout.write", side_effect=lambda text: output.append(text)),
        ):
            status = main.run_literature_review(
                project_id=self.project_id,
                question="How does generative AI affect university lecturers?",
                data_classification="public",
                model="test-model",
                limit=5,
                crossref_client=crossref,
            )

        self.assertEqual(status, 0)
        self.assertEqual(ai_client.generate.call_count, 2)
        state = StateStore(self.project_dir).load()
        self.assertEqual(len(state["tasks"]), 1)
        task = next(iter(state["tasks"].values()))
        self.assertEqual(task["status"], "requires_review")
        self.assertEqual(task["inputs"]["literature_search"]["provider"], "Crossref REST API")
        self.assertEqual(task["outputs"]["verification"]["status"], "requires_human_review")
        self.assertIsNotNone(task["outputs"]["verification"]["critic_result"])

        search_path = self.project_dir / task["inputs"]["literature_search"]["search_record_path"]
        search_record = json.loads(search_path.read_text(encoding="utf-8"))
        self.assertEqual(search_record["records"][0]["doi"], "10.1234/example")
        self.assertEqual(search_record["research_question"], task["inputs"]["research_question"])
        self.assertEqual(search_record["evidence_access"]["abstract_level_records"], 1)
        self.assertEqual(search_record["evidence_access"]["full_text_reviewed_records"], 0)
        self.assertTrue(search_record["evidence_access"]["provisional"])
        self.assertFalse(search_record["evidence_access"]["systematic_review"])
        self.assertTrue((search_path.parent / "analysis.json").is_file())
        self.assertFalse(task["outputs"]["agent_result"]["methodology"]["full_text_read"])
        retrieved_output = StringIO()
        with redirect_stdout(retrieved_output):
            result_status = main.main([
                "literature-review-result",
                "--project-id", self.project_id,
                "--task-id", task["task_id"],
            ])
        self.assertEqual(result_status, 0)
        self.assertIn("Critique: claims should be checked by a human.", retrieved_output.getvalue())

    def test_sensitive_classification_fails_before_crossref_search(self):
        crossref = Mock()
        with self.assertRaises(PermissionError):
            main.run_literature_review(
                project_id=self.project_id,
                question="Confidential question",
                data_classification="confidential",
                model="test-model",
                crossref_client=crossref,
            )
        crossref.search.assert_not_called()

    def test_agent_flags_source_ids_not_present_in_retrieved_records(self):
        analysis = {
            "evidence_map": [{
                "text": "Unsupported source attribution.",
                "source_ids": ["crossref:not-found"],
                "evidence_basis": "abstract",
            }],
            "themes": [],
            "theoretical_frameworks": [],
            "methods": [],
            "findings": [],
            "limitations": [],
            "research_gaps": [],
            "insufficient_information": [],
            "full_text_status": "No full text was read.",
        }
        client = Mock()
        client.generate.return_value = ProviderResponse(
            json.dumps(analysis), "gemini", "test-model"
        )
        result = LiteratureReviewAgent(client, "test-model").execute({
            "task_id": "task-validation",
            "research_question": "Question",
            "data_classification": "public",
            "literature_search": {"provider": "Crossref REST API"},
            "sources": [{"source_id": "crossref:known", "evidence_basis": "metadata_only"}],
        })

        self.assertIn(
            {"type": "unknown_source_ids", "source_ids": ["crossref:not-found"]},
            result.issues,
        )
        claim = result.findings[0]["evidence_map"][0]
        self.assertEqual(claim["source_link_status"], "unknown_source_ids")
        self.assertEqual(claim["validation_status"], "needs_validation")

    def test_agent_accepts_valid_source_ids_as_traceable_not_verified(self):
        analysis = {"evidence_map": [{
            "text": "The abstract concerns academic work.",
            "source_ids": ["crossref:known"],
            "evidence_basis": "abstract",
        }]}
        issues = LiteratureReviewAgent._validate_analysis(
            analysis, {"crossref:known"}
        )
        self.assertFalse(any(issue["type"] == "unknown_source_ids" for issue in issues))
        self.assertEqual(
            analysis["evidence_map"][0]["validation_status"],
            "source_linked_not_independently_verified",
        )

    def test_agent_marks_missing_source_ids_as_needing_validation(self):
        analysis = {"findings": [{
            "text": "A finding without traceable evidence.",
            "evidence_basis": "abstract",
        }]}
        issues = LiteratureReviewAgent._validate_analysis(analysis, {"crossref:known"})
        self.assertIn("missing_source_ids", {issue["type"] for issue in issues})
        self.assertEqual(analysis["findings"][0]["validation_status"], "needs_validation")

    def test_agent_accepts_uncited_claim_only_with_explicit_uncertainty_label(self):
        analysis = {"findings": [
            {"text": "Labelled conjecture.", "evidence_basis": "insufficient",
             "uncertainty_label": "hypothesis"},
            {"text": "Bogus label.", "evidence_basis": "insufficient",
             "uncertainty_label": "certain"},
        ]}
        issues = LiteratureReviewAgent._validate_analysis(analysis, {"crossref:known"})
        self.assertEqual(analysis["findings"][0]["validation_status"], "hypothesis")
        self.assertEqual(analysis["findings"][1]["validation_status"], "needs_validation")
        self.assertEqual(
            [i["type"] for i in issues if i.get("section") == "findings"].count("missing_source_ids"), 1)

    def test_no_document_or_prompt_forbids_ai_manuscript_drafting(self):
        root = Path(__file__).resolve().parent.parent
        for rel in ("agents/data_agent.py", "docs/AI_USAGE_REGISTER.md"):
            text = (root / rel).read_text(encoding="utf-8").lower()
            self.assertNotIn("never write text intended for direct inclusion", text)
            self.assertNotIn("must not write, rewrite, or paraphrase", text)

    def test_agent_does_not_citation_validate_operational_process_notes(self):
        analysis = {"process_notes": ["Crossref returned five records."]}
        issues = LiteratureReviewAgent._validate_analysis(analysis, set())
        self.assertFalse(any(issue.get("section") == "process_notes" for issue in issues))

    def test_agent_marks_insufficient_metadata_only_claims_as_needing_validation(self):
        analysis = {"findings": [{
            "text": "Potential finding inferred from title only.",
            "source_ids": ["crossref:known"],
            "evidence_basis": "metadata_only",
        }]}
        issues = LiteratureReviewAgent._validate_analysis(analysis, {"crossref:known"})
        self.assertIn("insufficient_evidence_for_claim", {issue["type"] for issue in issues})
        self.assertEqual(analysis["findings"][0]["validation_status"], "needs_validation")

    def test_agent_keeps_research_gap_claims_provisional_after_limited_search(self):
        analysis = {"research_gaps": [{
            "text": "The retrieved records may leave this question underexplored.",
            "source_ids": ["crossref:known"],
            "evidence_basis": "abstract",
        }]}
        issues = LiteratureReviewAgent._validate_analysis(analysis, {"crossref:known"})
        self.assertIn(
            "limited_search_cannot_establish_research_gap",
            {issue["type"] for issue in issues},
        )
        self.assertEqual(
            analysis["research_gaps"][0]["validation_status"], "needs_validation"
        )

    def test_agent_flags_unrecognized_sections_for_review(self):
        analysis = {"conclusion": "The literature proves the intervention works."}
        issues = LiteratureReviewAgent._validate_analysis(analysis, set())
        self.assertIn(
            {"type": "unexpected_analysis_section", "section": "conclusion"},
            issues,
        )

    def test_missing_gemini_key_saves_sources_but_does_not_fake_analysis(self):
        crossref = Mock(search=Mock(return_value=self.make_search_result()))
        with patch.object(main, "settings", SimpleNamespace(google_api_key=None)):
            status = main.run_literature_review(
                project_id=self.project_id,
                question="How does generative AI affect university lecturers?",
                data_classification="public",
                model="test-model",
                crossref_client=crossref,
            )

        self.assertEqual(status, 2)
        self.assertTrue(
            (self.project_dir / "03_data" / "metadata" / "literature_reviews").is_dir()
        )
        self.assertFalse((self.project_dir / "state.json").exists())


if __name__ == "__main__":
    unittest.main()
