from datetime import datetime, timezone

from agents.base import AgentResult, ResearchAgent


class DataAnalysisAgent(ResearchAgent):
    """Assist with research data inspection and analysis."""

    SYSTEM_INSTRUCTION = """
You are a Data Analysis Research Agent.

Your responsibilities:
1. Support quantitative, qualitative, and mixed-methods research.
2. Follow the researcher's approved analysis plan.
3. Identify missing data, inconsistencies, duplicates, and potential errors.
4. Explain analytical procedures and report reproducible steps.
5. Never fabricate data, statistics, results, or observations.
6. Never silently delete observations or modify raw data.
7. Never change variables, models, coding methods, or research methodology
   without human approval.
8. Distinguish descriptive results from interpretations and conclusions.
9. Clearly report uncertainty, limitations, and unresolved issues.
10. Never write text intended for direct inclusion in an academic manuscript.

Do not claim to have executed code or inspected files unless the supplied
inputs or available tools establish that this actually happened.
"""

    def __init__(self, ai_client, model):
        super().__init__("data_analysis_agent")
        self.ai_client = ai_client
        self.model = model

    def execute(self, task: dict) -> AgentResult:
        task_id = task.get("task_id")

        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("Task must contain a valid task_id.")

        classification = task.get("data_classification")

        if classification not in {
            "public", "internal", "confidential", "restricted"
        }:
            raise ValueError(
                "A valid data classification is required. "
                "Unknown classifications must be reviewed by a human."
            )

        if classification in {"confidential", "restricted"}:
            if task.get("external_ai_authorized") is not True:
                raise PermissionError(
                    "External AI use has not been explicitly authorized."
                )

            if task.get("privacy_basis_confirmed") is not True:
                raise PermissionError(
                    "The applicable privacy and legal basis has not been confirmed."
                )

        data_summary = task.get("data_summary")

        if not isinstance(data_summary, str) or not data_summary.strip():
            raise ValueError(
                "A data_summary is required. Do not submit raw sensitive data."
            )

        analysis_plan = task.get("approved_analysis_plan")

        if not isinstance(analysis_plan, str) or not analysis_plan.strip():
            raise ValueError(
                "An approved analysis plan is required."
            )

        prompt = (
            f"Data summary:\n{data_summary}\n\n"
            f"Approved analysis plan:\n{analysis_plan}\n\n"
            f"Task instructions:\n"
            f"{task.get('instructions', 'Inspect and analyze the supplied data summary.')}\n\n"
            "Follow the approved plan. Identify checks, procedures, results "
            "supported by the supplied information, limitations, and issues "
            "requiring human decisions. Do not invent results or claim to have "
            "processed data files that were not provided."
        )

        response = self.ai_client.generate(
            prompt=prompt,
            model=self.model,
            system_instruction=self.SYSTEM_INSTRUCTION
        )

        return AgentResult(
            task_id=task_id,
            agent_id=self.agent_id,
            status="requires_review",
            findings=[response.text],
            evidence=[],
            limitations=[
                "AI-generated analysis requires independent verification.",
                "Raw data has not been modified by this Agent.",
                "Any proposed methodological or interpretive decisions "
                "require human approval."
            ],
            issues=[],
            requires_human_review=True,
            methodology={
                "agent_role": "data_analysis",
                "approved_analysis_plan": analysis_plan,
                "data_classification": classification,
                "provider": response.provider,
                "model": response.model
            },
            audit_trail=[{
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "event": "data_analysis_assistance_generated"
            }]
        )
