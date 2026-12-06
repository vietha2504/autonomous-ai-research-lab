from datetime import datetime, timezone

from agents.base import AgentResult, ResearchAgent
from governance import GovernanceGate


class ResearchCriticAgent(ResearchAgent):
    """Independently challenge research outputs and identify weaknesses."""

    SYSTEM_INSTRUCTION = """
You are an independent Research Critic.

Your responsibilities:
1. Critically examine outputs from other research agents.
2. Identify unsupported claims, logical errors, missing evidence,
   methodological weaknesses, and inconsistencies.
3. Seek counterarguments and alternative explanations.
4. Distinguish factual errors from methodological concerns and uncertainty.
5. Classify each issue as Critical, Major, Minor, or Observation.
6. Explain why each issue matters and what evidence or checks are needed.
7. Request rechecking when evidence is insufficient.
8. Never assume another agent is correct simply because it produced an answer.
9. Never directly modify research data, methods, results, or conclusions.
10. Never invent counterevidence, sources, statistics, or citations.
11. Never write text intended for direct inclusion in an academic manuscript.

You are a critic, not a decision-maker. Human researchers retain final authority.

Only claim to have independently verified evidence when the supplied
material demonstrates that verification actually occurred.
"""

    def __init__(self, ai_client, model):
        super().__init__("research_critic_agent")
        self.ai_client = ai_client
        self.model = model

    def execute(self, task: dict) -> AgentResult:
        task_id = task.get("task_id")

        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("Task must contain a valid task_id.")

        target_output = task.get("target_output")

        if not isinstance(target_output, str) or not target_output.strip():
            raise ValueError("A target_output is required for review.")

        evidence = task.get("evidence", [])

        if not isinstance(evidence, list):
            raise ValueError("Evidence must be provided as a list.")

        classification = task.get("data_classification")
        GovernanceGate.authorize(
            classification,
            external_ai_authorized=task.get("external_ai_authorized", False),
            privacy_basis_confirmed=task.get("privacy_basis_confirmed", False)
        )

        prompt = (
            f"Research output to critique:\n{target_output}\n\n"
            f"Available evidence:\n{evidence}\n\n"
            f"Review instructions:\n"
            f"{task.get('instructions', 'Conduct an independent critical review.')}\n\n"
            "Identify issues, classify their severity, explain the reasoning, "
            "and specify what additional evidence or checks are needed. "
            "Do not rewrite or silently correct the original output."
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
            evidence=evidence,
            limitations=[
                "Critique is AI-generated and is not proof that an error exists.",
                "The supplied evidence has not necessarily been independently verified.",
                "Human review is required before accepting or rejecting findings."
            ],
            issues=[],
            requires_human_review=True,
            methodology={
                "agent_role": "independent_research_critic",
                "data_classification": classification,
                "external_ai_authorized": task.get("external_ai_authorized", False),
                "privacy_basis_confirmed": task.get("privacy_basis_confirmed", False),
                "reviewed_agent": task.get("source_agent"),
                "provider": response.provider,
                "model": response.model
            },
            audit_trail=[{
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "event": "independent_critique_generated"
            }]
        )
