from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentResult:
    """Standard output structure for every research agent."""

    task_id: str
    agent_id: str
    status: str

    findings: list[Any] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    issues: list[dict[str, Any]] = field(default_factory=list)

    requires_human_review: bool = True

    methodology: dict[str, Any] = field(default_factory=dict)
    audit_trail: list[dict[str, Any]] = field(default_factory=list)


class ResearchAgent(ABC):
    """Base class defining the common structure of research agents."""

    VALID_STATUSES = {
        "completed",
        "failed",
        "blocked",
        "requires_review"
    }

    def __init__(self, agent_id: str):
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID cannot be empty.")

        self.agent_id = agent_id

    @abstractmethod
    def execute(self, task: dict[str, Any]) -> AgentResult:
        """Execute an assigned research task."""
        ...

    def validate_result(self, result: AgentResult, task_id: str) -> None:
        """Validate the standard structure of an agent result."""

        if not isinstance(result, AgentResult):
            raise TypeError("Agent must return an AgentResult.")

        if result.agent_id != self.agent_id:
            raise ValueError("Agent ID mismatch.")

        if result.task_id != task_id:
            raise ValueError("Task ID mismatch.")

        if result.status not in self.VALID_STATUSES:
            raise ValueError("Invalid agent result status.")

        if not isinstance(result.requires_human_review, bool):
            raise ValueError("Human review flag must be boolean.")
