from dataclasses import dataclass, field
from datetime import datetime, timezone

from agents.base import AgentResult
from agents.orchestrator import CentralOrchestrator


@dataclass
class ExecutionRecord:
    """Record the execution history of one agent task."""

    task_id: str
    agent_id: str
    status: str
    attempts: int
    result: AgentResult | None = None
    error: str | None = None
    audit_trail: list[dict] = field(default_factory=list)


class ExecutionFailed(RuntimeError):
    """Raised when an agent task cannot be executed successfully."""

    def __init__(self, record: ExecutionRecord):
        self.record = record
        super().__init__(
            f"Task {record.task_id} failed after "
            f"{record.attempts} attempt(s): {record.error}"
        )


class ExecutionEngine:
    """Execute agents with controlled technical retries and audit logging."""

    MAX_RETRIES = 3
    RETRYABLE_EXCEPTIONS = (TimeoutError, ConnectionError)

    def __init__(self, orchestrator: CentralOrchestrator):
        self.orchestrator = orchestrator

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    def execute(self, agent_id: str, task: dict) -> ExecutionRecord:
        """Execute one task, retrying explicitly retryable technical errors."""

        if not isinstance(task, dict):
            raise TypeError("Task must be a dictionary.")

        task_id = task.get("task_id")

        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("Task must contain a valid task_id.")

        record = ExecutionRecord(
            task_id=task_id,
            agent_id=agent_id,
            status="running",
            attempts=0
        )

        for attempt in range(1, self.MAX_RETRIES + 2):
            record.attempts = attempt

            record.audit_trail.append({
                "timestamp": self._now(),
                "event": "execution_started",
                "attempt": attempt,
                "agent_id": agent_id,
                "task_id": task_id
            })

            try:
                result = self.orchestrator.dispatch(agent_id, task)

                record.result = result
                record.status = (
                    "requires_review"
                    if result.requires_human_review
                    or result.status == "requires_review"
                    else result.status
                )

                record.audit_trail.append({
                    "timestamp": self._now(),
                    "event": "execution_finished",
                    "attempt": attempt,
                    "status": record.status
                })

                return record

            except self.RETRYABLE_EXCEPTIONS as exc:
                record.error = (
                    f"{type(exc).__name__}: {exc}"
                )

                record.audit_trail.append({
                    "timestamp": self._now(),
                    "event": "technical_error",
                    "attempt": attempt,
                    "error_type": type(exc).__name__
                })

                if attempt > self.MAX_RETRIES:
                    break

                record.audit_trail.append({
                    "timestamp": self._now(),
                    "event": "retry_scheduled",
                    "next_attempt": attempt + 1
                })

            except Exception as exc:
                record.error = (
                    f"{type(exc).__name__}: {exc}"
                )
                record.status = "blocked"

                record.audit_trail.append({
                    "timestamp": self._now(),
                    "event": "execution_blocked",
                    "attempt": attempt,
                    "error_type": type(exc).__name__
                })

                raise ExecutionFailed(record) from exc

        record.status = "blocked"

        record.audit_trail.append({
            "timestamp": self._now(),
            "event": "retry_limit_reached",
            "maximum_retries": self.MAX_RETRIES
        })

        raise ExecutionFailed(record)
