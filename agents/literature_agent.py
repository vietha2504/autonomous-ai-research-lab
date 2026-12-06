from datetime import datetime, timezone

from agents.base import AgentResult, ResearchAgent
from governance import GovernanceGate


class LiteratureReviewAgent(ResearchAgent):
    """Assist with structured literature review tasks."""

    SYSTEM_INSTRUCTION = """
You are a Literature Review Research Agent.

Your responsibilities:
1. Help identify and assess relevant academic and institutional literature.
2. Distinguish peer-reviewed research, working papers, institutional reports,
   government sources, and other materials.
3. Identify research methods, findings, limitations, and disagreements.
4. Never invent sources, authors, titles, DOIs, URLs, or findings.
5. Never claim that a source has been verified unless verification evidence
   is explicitly available.
6. Distinguish established evidence from interpretation and uncertainty.
7. Report missing information rather than guessing.
8. Do not write or draft text intended for direct inclusion in an academic
   manuscript.

Return a structured analysis. Clearly identify claims that need human
verification.
"""

    def __init__(self, ai_client, model):
        super().__init__("literature_review_agent")
        self.ai_client = ai_client
        self.model = model

    def execute(self, task: dict) -> AgentResult:
        task_id = task.get("task_id")

        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("Task must contain a valid task_id.")

        research_question = task.get("research_question")
        if not isinstance(research_question, str) or not research_question.strip():
            raise ValueError("A research_question is required.")

        classification = task.get("data_classification")
        GovernanceGate.authorize(
            classification,
            external_ai_authorized=task.get("external_ai_authorized", False),
            privacy_basis_confirmed=task.get("privacy_basis_confirmed", False)
        )

        prompt = (
            f"Research question:\n{research_question}\n\n"
            f"Task instructions:\n{task.get('instructions', 'Assess relevant literature.')}\n\n"
            f"Source scope:\n{task.get('source_scope', 'Academic and institutional sources.')}\n\n"
            "Analyze the task. Do not invent citations or claim to have searched "
            "databases or verified sources unless the supplied inputs establish "
            "that this work was actually performed."
        )

        response = self.ai_client.generate(
            prompt=prompt,
            model=self.model,
            system_instruction=self.SYSTEM_INSTRUCTION,
            data_classification=classification,
            external_ai_authorized=task.get("external_ai_authorized", False),
            privacy_basis_confirmed=task.get("privacy_basis_confirmed", False)
        )

        return AgentResult(
            task_id=task_id,
            agent_id=self.agent_id,
            status="requires_review",
            findings=[response.text],
            evidence=[],
            limitations=[
                "AI-generated analysis is not independently verified.",
                "Sources and bibliographic details require human verification.",
                "No database search is performed by this Agent unless a search "
                "tool is explicitly provided."
            ],
            issues=[],
            requires_human_review=True,
            methodology={
                "agent_role": "literature_review",
                "data_classification": classification,
                "external_ai_authorized": task.get("external_ai_authorized", False),
                "privacy_basis_confirmed": task.get("privacy_basis_confirmed", False),
                "model": response.model,
                "provider": response.provider
            },
            audit_trail=[{
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "event": "literature_analysis_generated"
            }]
        )
