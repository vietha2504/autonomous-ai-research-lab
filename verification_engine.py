from dataclasses import dataclass, field
from datetime import datetime, timezone

from agents.base import AgentResult
from agents.orchestrator import CentralOrchestrator


@dataclass
class VerificationRecord:
    """Record structural checks and independent critique."""

    task_id: str
    status: str
    structural_valid: bool
    critic_result: AgentResult | None = None
    issues: list[str] = field(default_factory=list)
    audit_trail: list[dict] = field(default_factory=list)


class VerificationEngine:
    """Validate agent outputs and coordinate independent critique."""

    def __init__(
        self,
        orchestrator: CentralOrchestrator,
        critic_agent_id="research_critic_agent"
    ):
        self.orchestrator = orchestrator
        self.critic_agent_id = critic_agent_id

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    def verify(
        self,
        result: AgentResult,
        evidence=None
    ) -> VerificationRecord:
        """Check result structure and request independent critique."""

        if not isinstance(result, AgentResult):
            raise TypeError("Verification requires an AgentResult.")

        issues = []

        if not result.task_id:
            issues.append("Missing task ID.")

        if not result.agent_id:
            issues.append("Missing agent ID.")

        if not result.findings:
            issues.append("No findings were supplied.")

        if not result.methodology:
            issues.append("Methodology information is missing.")

        if not result.audit_trail:
            issues.append("Agent audit trail is missing.")

        structural_valid = len(issues) == 0

        record = VerificationRecord(
            task_id=result.task_id,
            status="blocked" if not structural_valid else "requires_human_review",
            structural_valid=structural_valid,
            issues=issues
        )

        record.audit_trail.append({
            "timestamp": self._now(),
            "event": "structural_verification",
            "valid": structural_valid,
            "issues": issues.copy()
        })

        if not structural_valid:
            return record

        if self.critic_agent_id not in self.orchestrator.list_agents():
            record.issues.append("Research Critic Agent is not registered.")
            record.status = "blocked"
            return record

        available_evidence = evidence if evidence is not None else result.evidence

        if not isinstance(available_evidence, list):
            record.issues.append("Evidence must be a list.")
            record.status = "blocked"
            return record

        critique_task = {
            "task_id": f"critique_{result.task_id}",
            "source_agent": result.agent_id,
            "target_output": "\n".join(
                str(item) for item in result.findings
            ),
            "evidence": available_evidence,
            "data_classification": result.methodology.get("data_classification"),
            "external_ai_authorized": result.methodology.get(
                "external_ai_authorized", False
            ),
            "privacy_basis_confirmed": result.methodology.get(
                "privacy_basis_confirmed", False
            ),
            "instructions": (
                "Independently critique this research output. "
                "Identify unsupported claims, methodological weaknesses, "
                "counterarguments and unresolved uncertainties."
            )
        }

        try:
            critic_result = self.orchestrator.dispatch(
                self.critic_agent_id,
                critique_task
            )

            record.critic_result = critic_result

            record.audit_trail.append({
                "timestamp": self._now(),
                "event": "independent_critique_completed",
                "critic_agent_id": self.critic_agent_id,
                "critic_status": critic_result.status
            })

        except Exception as exc:
            record.issues.append(
                f"Independent critique failed: {type(exc).__name__}"
            )
            record.status = "blocked"

        # Structural validation and AI critique do not establish truth.
        # Human review remains mandatory.
        record.audit_trail.append({
            "timestamp": self._now(),
            "event": "human_review_required",
            "reason": "AI verification cannot establish scientific validity."
        })

        return record
