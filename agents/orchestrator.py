from datetime import datetime, timezone

from agents.base import AgentResult, ResearchAgent


class CentralOrchestrator:
    """Register research agents and coordinate task execution."""

    def __init__(self):
        self.agents: dict[str, ResearchAgent] = {}

    def register_agent(self, agent: ResearchAgent) -> None:
        """Register a specialist agent."""

        if not isinstance(agent, ResearchAgent):
            raise TypeError("Registered agent must inherit ResearchAgent.")

        if agent.agent_id in self.agents:
            raise ValueError(f"Agent already registered: {agent.agent_id}")

        self.agents[agent.agent_id] = agent

    def list_agents(self) -> list[str]:
        """Return registered agent IDs."""

        return sorted(self.agents.keys())

    def dispatch(self, agent_id: str, task: dict) -> AgentResult:
        """Send a task to an agent and validate its result."""

        if agent_id not in self.agents:
            raise KeyError(f"Agent not registered: {agent_id}")

        if not isinstance(task, dict):
            raise TypeError("Task must be a dictionary.")

        task_id = task.get("task_id")

        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("Task must contain a valid task_id.")

        agent = self.agents[agent_id]
        result = agent.execute(task)

        agent.validate_result(result, task_id)

        result.audit_trail.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": "task_dispatched_and_result_validated",
            "agent_id": agent_id,
            "task_id": task_id
        })

        return result
