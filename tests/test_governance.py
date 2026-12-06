import unittest
from unittest.mock import Mock, patch

from agents.critic_agent import ResearchCriticAgent
from agents.data_agent import DataAnalysisAgent
from agents.literature_agent import LiteratureReviewAgent
from governance import GovernanceGate
from providers.client import AIClient
from providers.gemini import GeminiProvider
from providers.manager import ProviderManager
from research_runtime import ResearchRuntime


class GovernanceGateTests(unittest.TestCase):
    def test_unknown_or_missing_classification_fails_closed(self):
        for classification in (None, "unclassified", "PUBLIC"):
            with self.subTest(classification=classification):
                with self.assertRaises(PermissionError):
                    GovernanceGate.authorize(classification)

    def test_sensitive_data_requires_both_approvals(self):
        for classification in ("confidential", "restricted"):
            with self.subTest(classification=classification):
                with self.assertRaises(PermissionError):
                    GovernanceGate.authorize(classification)
                with self.assertRaises(PermissionError):
                    GovernanceGate.authorize(
                        classification, external_ai_authorized=True
                    )
                self.assertEqual(
                    GovernanceGate.authorize(
                        classification,
                        external_ai_authorized=True,
                        privacy_basis_confirmed=True
                    ),
                    classification
                )

    def test_each_agent_blocks_unclassified_input_before_client_call(self):
        cases = (
            (DataAnalysisAgent, {
                "task_id": "task-1",
                "data_summary": "summary",
                "approved_analysis_plan": "plan"
            }),
            (LiteratureReviewAgent, {
                "task_id": "task-1",
                "research_question": "question"
            }),
            (ResearchCriticAgent, {
                "task_id": "task-1",
                "target_output": "finding",
                "evidence": []
            })
        )
        for agent_type, task in cases:
            with self.subTest(agent=agent_type.__name__):
                client = Mock()
                with self.assertRaises(PermissionError):
                    agent_type(client, "test-model").execute(task)
                client.generate.assert_not_called()

    def test_client_and_manager_gate_direct_calls(self):
        provider = Mock()
        manager = ProviderManager(provider)
        client = AIClient(manager, usage_tracker=Mock())

        with self.assertRaises(PermissionError):
            client.generate("prompt", "model")
        provider.generate.assert_not_called()

        with self.assertRaises(PermissionError):
            manager.generate("prompt", "model")
        provider.generate.assert_not_called()

    def test_gemini_provider_gates_direct_calls_before_network(self):
        provider = GeminiProvider(api_key="test-key")
        with patch("providers.gemini.httpx.Client") as http_client:
            with self.assertRaises(PermissionError):
                provider.generate("prompt", "model")
        http_client.assert_not_called()

    def test_authorized_context_reaches_provider(self):
        provider = Mock()
        manager = ProviderManager(provider)
        provider.generate.return_value = Mock(
            provider="test", model="test-model", input_tokens=1,
            output_tokens=1, text="ok"
        )

        manager.generate(
            "prompt", "test-model", data_classification="restricted",
            external_ai_authorized=True, privacy_basis_confirmed=True
        )

        self.assertEqual(
            provider.generate.call_args.kwargs["data_classification"],
            "restricted"
        )
        self.assertTrue(
            provider.generate.call_args.kwargs["external_ai_authorized"]
        )
        self.assertTrue(
            provider.generate.call_args.kwargs["privacy_basis_confirmed"]
        )

    def test_runtime_rejects_before_persisting_input(self):
        task_manager = Mock()
        runtime = ResearchRuntime(task_manager, Mock(), Mock())

        with self.assertRaises(PermissionError):
            runtime.run_task("literature_review_agent", {"research_question": "q"})

        task_manager.create_task.assert_not_called()


if __name__ == "__main__":
    unittest.main()
