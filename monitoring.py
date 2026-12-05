from pathlib import Path
from collections import Counter

from state_store import StateStore
from providers.usage import UsageTracker


class ResearchMonitor:
    """Collect operational metrics without exposing research content."""

    def __init__(self, project_dir, log_dir="logs"):
        self.project_dir = Path(project_dir)
        self.log_dir = Path(log_dir)
        self.store = StateStore(self.project_dir)
        self.usage = UsageTracker(self.log_dir)

    def snapshot(self):
        state = self.store.load()

        tasks = list(state["tasks"].values())
        workflows = list(state["workflows"].values())

        task_statuses = Counter(
            task.get("status", "unknown") for task in tasks
        )

        workflow_statuses = Counter(
            workflow.get("status", "unknown")
            for workflow in workflows
        )

        history = state.get("history", [])

        return {
            "research_id": state["research_id"],
            "tasks": {
                "total": len(tasks),
                "statuses": dict(task_statuses)
            },
            "workflows": {
                "total": len(workflows),
                "statuses": dict(workflow_statuses)
            },
            "recent_events": len(history[-10:]),
            "usage": self.usage.summary(),
            "error_log_entries": self._count_errors()
        }

    def _count_errors(self):
        """Count error-level log entries without exposing log contents."""

        log_file = self.log_dir / "research_lab.log"

        if not log_file.exists():
            return 0

        with log_file.open("r", encoding="utf-8") as file:
            return sum(
                " | ERROR | " in line
                for line in file
            )

    def display(self):
        data = self.snapshot()

        print("=" * 52)
        print("AUTONOMOUS AI RESEARCH LAB - MONITORING")
        print("=" * 52)

        print(f"Research ID: {data['research_id']}")

        print("\nTASKS")
        print(f"Total: {data['tasks']['total']}")
        for status, count in data["tasks"]["statuses"].items():
            print(f"  {status}: {count}")

        print("\nWORKFLOWS")
        print(f"Total: {data['workflows']['total']}")
        for status, count in data["workflows"]["statuses"].items():
            print(f"  {status}: {count}")

        print("\nAI USAGE")
        usage = data["usage"]
        print(f"Requests: {usage['requests']}")
        print(f"Input tokens: {usage['input_tokens']}")
        print(f"Output tokens: {usage['output_tokens']}")
        print(f"Estimated cost: {usage['estimated_cost']:.8f}")
        print(f"Cost records: {usage['cost_records']}")

        print("\nSYSTEM")
        print(f"Recent events: {data['recent_events']}")
        print(f"Error log entries: {data['error_log_entries']}")
        print("=" * 52)

        return data
