from datetime import datetime, timezone
import json

from agents.base import AgentResult, ResearchAgent
from governance import GovernanceGate


class LiteratureReviewAgent(ResearchAgent):
    """Analyze retrieved scholarly metadata and abstracts with source IDs."""

    SYSTEM_INSTRUCTION = """
You are a Literature Review Research Agent.

Analyze only the supplied scholarly records. Crossref returns metadata and
sometimes abstracts, not full text. Distinguish abstract-level evidence from
metadata-only records. Never claim to have read full text. Never invent
citations, DOIs, authors, methods, findings, theoretical frameworks, or results.
Cite only supplied source IDs, and state when evidence is insufficient. Identify
disciplines and theoretical frameworks only when supported by the records; do
not restrict the question to Economics or assume that econometric methods are
inherently superior. This workflow returns structured analysis rather than
manuscript prose. Return valid JSON with an evidence_map and arrays named
themes, theoretical_frameworks, methods, findings, limitations, research_gaps,
literature_establishes, evidence_suggests, remains_uncertain,
further_investigation, and insufficient_information. Every academic-claim item
must include text, source_ids, and evidence_basis. A claim that cannot cite
a supplied source_id must instead carry uncertainty_label set to one of
unverified, hypothesis, or needs_validation. For methods, explain fit to
the question only when the supplied evidence supports that assessment.
"""

    ANALYSIS_SECTIONS = (
        "evidence_map", "themes", "theoretical_frameworks", "methods", "findings",
        "limitations", "research_gaps", "literature_establishes",
        "evidence_suggests", "remains_uncertain", "further_investigation",
    )
    METADATA_INSUFFICIENT_SECTIONS = {
        "theoretical_frameworks", "methods", "findings", "limitations", "research_gaps",
        "literature_establishes", "evidence_suggests", "remains_uncertain",
        "further_investigation",
    }
    UNCERTAINTY_LABELS = {"unverified", "hypothesis", "needs_validation"}
    OPERATIONAL_SECTIONS = {
        "insufficient_information", "full_text_status", "process_notes",
        "search_scope", "evidence_access", "provisional", "systematic_review",
    }

    def __init__(self, ai_client, model):
        super().__init__("literature_review_agent")
        self.ai_client = ai_client
        self.model = model

    @classmethod
    def _validate_analysis(cls, analysis, known_source_ids):
        issues = []
        allowed_sections = set(cls.ANALYSIS_SECTIONS) | cls.OPERATIONAL_SECTIONS
        for section in analysis:
            if section not in allowed_sections:
                issues.append({"type": "unexpected_analysis_section", "section": section})
        required_sections = cls.ANALYSIS_SECTIONS + (
            "insufficient_information", "full_text_status",
        )
        for section in required_sections:
            if section not in analysis:
                issues.append({"type": "missing_analysis_section", "section": section})

        invalid_source_ids = set()
        for section in cls.ANALYSIS_SECTIONS:
            items = analysis.get(section, [])
            if not isinstance(items, list):
                issues.append({"type": "invalid_analysis_section", "section": section})
                continue
            for item in items:
                if not isinstance(item, dict):
                    issues.append({"type": "invalid_analysis_item", "section": section})
                    continue
                malformed_claim = False
                if not isinstance(item.get("text"), str) or not item["text"].strip():
                    issues.append({"type": "missing_analysis_text", "section": section})
                    malformed_claim = True
                source_ids = item.get("source_ids", [])
                if not isinstance(source_ids, list):
                    issues.append({"type": "invalid_source_id_list", "section": section})
                    item["validation_status"] = "needs_validation"
                    continue
                if not source_ids:
                    label = item.get("uncertainty_label")
                    item["source_link_status"] = "missing"
                    if label in cls.UNCERTAINTY_LABELS:
                        # Explicitly labelled as unsupported: transparent, not a citation failure.
                        item["validation_status"] = label
                        continue
                    issues.append({
                        "type": "missing_source_ids",
                        "section": section,
                    })
                    item["validation_status"] = "needs_validation"
                if item.get("evidence_basis") not in {
                    "abstract", "metadata_only", "mixed", "insufficient"
                }:
                    issues.append({"type": "invalid_evidence_basis", "section": section})
                    malformed_claim = True
                invalid_for_item = [
                    source_id for source_id in source_ids
                    if not isinstance(source_id, str) or source_id not in known_source_ids
                ]
                invalid_source_ids.update(str(source_id) for source_id in invalid_for_item)
                if invalid_for_item:
                    item["source_link_status"] = "unknown_source_ids"
                    item["validation_status"] = "needs_validation"
                elif source_ids:
                    item["source_link_status"] = "linked_to_current_run"
                    basis = item.get("evidence_basis")
                    if section == "research_gaps":
                        item["validation_status"] = "needs_validation"
                        issues.append({
                            "type": "limited_search_cannot_establish_research_gap",
                            "section": section,
                        })
                        continue
                    if (
                        malformed_claim
                        or basis == "insufficient"
                        or (basis == "metadata_only" and section in cls.METADATA_INSUFFICIENT_SECTIONS)
                    ):
                        item["validation_status"] = "needs_validation"
                        issues.append({
                            "type": "insufficient_evidence_for_claim",
                            "section": section,
                        })
                    else:
                        # A source link is traceability, not truth verification.
                        item["validation_status"] = "source_linked_not_independently_verified"
        if invalid_source_ids:
            issues.append({
                "type": "unknown_source_ids",
                "source_ids": sorted(str(item) for item in invalid_source_ids),
            })
        if not isinstance(analysis.get("insufficient_information"), list):
            issues.append({"type": "invalid_insufficient_information"})
        if not isinstance(analysis.get("full_text_status"), str):
            issues.append({"type": "invalid_full_text_status"})
        # Operational notes describe the process, not academic claims, so they
        # intentionally do not require source citations.
        return issues

    def execute(self, task: dict) -> AgentResult:
        task_id = task.get("task_id")
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("Task must contain a valid task_id.")

        classification = task.get("data_classification")
        external_authorized = task.get("external_ai_authorized", False)
        privacy_confirmed = task.get("privacy_basis_confirmed", False)
        GovernanceGate.authorize(
            classification,
            external_ai_authorized=external_authorized,
            privacy_basis_confirmed=privacy_confirmed,
        )

        research_question = task.get("research_question")
        if not isinstance(research_question, str) or not research_question.strip():
            raise ValueError("A research_question is required.")

        sources = task.get("sources")
        if not isinstance(sources, list) or not sources:
            raise ValueError("At least one retrieved scholarly source is required.")
        known_source_ids = {
            source.get("source_id")
            for source in sources
            if isinstance(source, dict) and isinstance(source.get("source_id"), str)
        }
        if not known_source_ids:
            raise ValueError("Retrieved sources must have source IDs.")

        search = task.get("literature_search", {})
        source_payload = json.dumps(sources, ensure_ascii=False, indent=2)
        prompt = (
            f"Research question:\n{research_question}\n\n"
            f"Search provider: {search.get('provider', 'unspecified')}\n"
            f"Search query: {search.get('search_query', 'unspecified')}\n\n"
            f"Task instructions:\n{task.get('instructions', 'Assess the supplied records.')}\n\n"
            "Retrieved source records (the only evidence you may use):\n"
            f"{source_payload}\n\n"
            "Abstracts are abstract-level evidence; records without abstracts "
            "are metadata-only evidence. Full text is unavailable and unread. "
            "Do not infer methods, findings, or limitations from metadata alone. "
            "This is a limited initial Crossref search, not a systematic or "
            "comprehensive review. Qualify all synthesis by the retrieved "
            "records, avoid claims about the whole literature, and mark every "
            "research-gap claim as requiring further search and validation. "
            "Use literature_establishes only for claims directly supported "
            "within this limited corpus; use evidence_suggests, remains_uncertain, "
            "and further_investigation to separate provisional interpretations. "
            "Use only supplied source_id values. State when evidence is not "
            "sufficient. Return valid JSON only."
        )
        response = self.ai_client.generate(
            prompt=prompt,
            model=self.model,
            system_instruction=self.SYSTEM_INSTRUCTION,
            data_classification=classification,
            external_ai_authorized=external_authorized,
            privacy_basis_confirmed=privacy_confirmed,
        )

        issues = []
        try:
            analysis = json.loads(response.text)
            if not isinstance(analysis, dict):
                raise ValueError("AI response must be a JSON object")
        except (TypeError, ValueError):
            analysis = {
                "analysis_parse_error": "AI response was not valid JSON.",
                "unparsed_response": response.text,
                "insufficient_information": [
                    "The AI response could not be validated as structured analysis."
                ],
                "full_text_status": "No full text was retrieved or read.",
            }
            issues.append({"type": "invalid_structured_analysis"})
        issues.extend(self._validate_analysis(analysis, known_source_ids))

        return AgentResult(
            task_id=task_id,
            agent_id=self.agent_id,
            status="requires_review",
            findings=[analysis],
            evidence=sources,
            limitations=[
                "AI analysis and Research Critic review do not independently verify scientific truth.",
                "Only Crossref metadata and supplied abstracts were analyzed; no full text was retrieved or read.",
                "Crossref records can be incomplete or inaccurate and require human verification.",
            ],
            issues=issues,
            requires_human_review=True,
            methodology={
                "agent_role": "literature_review",
                "data_classification": classification,
                "external_ai_authorized": external_authorized,
                "privacy_basis_confirmed": privacy_confirmed,
                "search_provider": search.get("provider"),
                "search_query": search.get("search_query"),
                "searched_at": search.get("searched_at"),
                "record_count": len(sources),
                "evidence_scope": search.get("evidence_scope"),
                "evidence_access": search.get("evidence_access"),
                "provisional": True,
                "systematic_review": False,
                "source_ids": sorted(known_source_ids),
                "full_text_read": False,
                "model": response.model,
                "provider": response.provider,
            },
            audit_trail=[{
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "event": "literature_analysis_generated",
                "source_count": len(sources),
            }],
        )
