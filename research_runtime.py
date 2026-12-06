from datetime import datetime, timezone

from agents.base import AgentResult
from execution_engine import ExecutionEngine, ExecutionFailed
from task_manager import TaskManager
from verification_engine import VerificationEngine
from governance import GovernanceGate


class ResearchRuntime:
    """Integrate task management, agent execution, and verification."""

    def __init__(
        self,
        task_manager: TaskManager,
        execution_engine: ExecutionEngine,
        verification_engine: VerificationEngine
    ):
        self.task_manager = task_manager
        self.execution_engine = execution_engine
        self.verification_engine = verification_engine

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _result_to_dict(result: AgentResult):
        return {
            "task_id": result.task_id,
            "agent_id": result.agent_id,
            "status": result.status,
            "findings": result.findings,
            "evidence": result.evidence,
            "limitations": result.limitations,
            "issues": result.issues,
            "requires_human_review": result.requires_human_review,
            "methodology": result.methodology,
            "audit_trail": result.audit_trail
        }

    @staticmethod
    def _verification_to_dict(record):
        return {
            "status": record.status,
            "structural_valid": record.structural_valid,
            "issues": record.issues,
            "critic_result": (
                ResearchRuntime._result_to_dict(record.critic_result)
                if record.critic_result else None
            ),
            "audit_trail": record.audit_trail
        }

    def _save_outputs(self, task_id, outputs):
        with self.task_manager.store.transaction() as state:
            task = state["tasks"].get(task_id)

            if task is None:
                raise KeyError(f"Task not found: {task_id}")

            task["outputs"] = outputs
            task["updated_at"] = self._now()

            state["history"].append({
                "timestamp": self._now(),
                "event": "research_runtime_outputs_saved",
                "task_id": task_id
            })

    def run_task(self, agent_id, task):
        """Run, verify, and persist one research task."""

        if not isinstance(task, dict):
            raise TypeError("Task must be a dictionary.")

        GovernanceGate.authorize(
            task.get("data_classification"),
            external_ai_authorized=task.get("external_ai_authorized", False),
            privacy_basis_confirmed=task.get("privacy_basis_confirmed", False)
        )

        title = task.get("title", "Research task")

        managed_task = self.task_manager.create_task(
            title=title,
            description=task.get("instructions", ""),
            assigned_agent=agent_id,
            priority=task.get("priority", "normal"),
            inputs=task
        )

        task_id = managed_task["task_id"]
        execution_task = {**task, "task_id": task_id}

        self.task_manager.update_status(task_id, "running")

        try:
            execution = self.execution_engine.execute(
                agent_id,
                execution_task
            )

        except ExecutionFailed as exc:
            self.task_manager.update_status(task_id, "blocked")

            self._save_outputs(task_id, {
                "execution_status": "blocked",
                "error": str(exc),
                "attempts": exc.record.attempts,
                "audit_trail": exc.record.audit_trail
            })

            return self.task_manager.get_task(task_id)

        result = execution.result

        if result is None:
            self.task_manager.update_status(task_id, "blocked")
            self._save_outputs(task_id, {
                "execution_status": "blocked",
                "error": "Execution returned no result."
            })
            return self.task_manager.get_task(task_id)

        verification = self.verification_engine.verify(
            result,
            evidence=result.evidence
        )

        final_status = (
            "requires_review"
            if verification.status == "requires_human_review"
            else "blocked"
        )

        self.task_manager.update_status(task_id, final_status)

        outputs = {
            "execution_status": execution.status,
            "attempts": execution.attempts,
            "agent_result": self._result_to_dict(result),
            "verification": self._verification_to_dict(verification),
            "execution_audit_trail": execution.audit_trail,
            "human_approval_required": True
        }

        self._save_outputs(task_id, outputs)

        return self.task_manager.get_task(task_id)
