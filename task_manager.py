
from datetime import datetime, timezone
from uuid import uuid4

from state_store import StateStore
from storage_interface import StorageInterface


class TaskManager:
    """Create, track, and manage research tasks."""

    VALID_STATUSES = {
        "pending",
        "running",
        "completed",
        "failed",
        "blocked",
        "requires_review"
    }

    ALLOWED_TRANSITIONS = {
        "pending": {"running", "blocked"},
        "running": {"completed", "failed", "blocked", "requires_review"},
        "requires_review": {"completed", "blocked"},
        "blocked": {"pending", "running"},
        "failed": {"pending"},
        "completed": set()
    }

    VALID_PRIORITIES = {"low", "normal", "high", "critical"}

    def __init__(
        self,
        project_dir,
        store: StorageInterface | None = None
    ):
        self.store = store if store is not None else StateStore(project_dir)

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    def create_task(
        self,
        title,
        description="",
        assigned_agent=None,
        priority="normal",
        inputs=None
    ):
        """Create and persist a new research task."""

        if not isinstance(title, str) or not title.strip():
            raise ValueError("Task title cannot be empty.")

        if priority not in self.VALID_PRIORITIES:
            raise ValueError(f"Invalid priority: {priority}")

        now = self._now()
        task_id = f"task_{uuid4().hex}"

        task = {
            "task_id": task_id,
            "title": title.strip(),
            "description": description,
            "assigned_agent": assigned_agent,
            "priority": priority,
            "status": "pending",
            "inputs": inputs if inputs is not None else {},
            "outputs": {},
            "created_at": now,
            "updated_at": now
        }

        with self.store.transaction() as state:
            state["tasks"][task_id] = task

            state["history"].append({
                "timestamp": now,
                "event": "task_created",
                "task_id": task_id,
                "status": "pending"
            })

        return task

    def get_task(self, task_id):
        """Retrieve one task by its ID."""

        state = self.store.load()
        task = state["tasks"].get(task_id)

        if task is None:
            raise KeyError(f"Task not found: {task_id}")

        return task

    def list_tasks(self, status=None):
        """List all tasks, optionally filtered by status."""

        if status is not None and status not in self.VALID_STATUSES:
            raise ValueError(f"Invalid task status: {status}")

        state = self.store.load()
        tasks = list(state["tasks"].values())

        if status is not None:
            tasks = [
                task for task in tasks
                if task["status"] == status
            ]

        return tasks

    def update_status(self, task_id, status):
        """Change a task's status using valid transitions."""

        if status not in self.VALID_STATUSES:
            raise ValueError(f"Invalid task status: {status}")

        now = self._now()

        with self.store.transaction() as state:
            task = state["tasks"].get(task_id)

            if task is None:
                raise KeyError(f"Task not found: {task_id}")

            old_status = task["status"]

            if status not in self.ALLOWED_TRANSITIONS[old_status]:
                raise ValueError(
                    f"Invalid status transition: "
                    f"{old_status} -> {status}"
                )

            task["status"] = status
            task["updated_at"] = now

            state["history"].append({
                "timestamp": now,
                "event": "task_status_changed",
                "task_id": task_id,
                "old_status": old_status,
                "new_status": status
            })

        return task

    def complete_task(self, task_id, outputs=None):
        """Complete a running task and save its outputs."""

        now = self._now()

        with self.store.transaction() as state:
            task = state["tasks"].get(task_id)

            if task is None:
                raise KeyError(f"Task not found: {task_id}")

            old_status = task["status"]

            if "completed" not in self.ALLOWED_TRANSITIONS[old_status]:
                raise ValueError(
                    f"Cannot complete task from status: {old_status}"
                )

            task["status"] = "completed"
            task["outputs"] = outputs if outputs is not None else {}
            task["updated_at"] = now

            state["history"].append({
                "timestamp": now,
                "event": "task_completed",
                "task_id": task_id,
                "old_status": old_status,
                "new_status": "completed"
            })

        return task

    def approve_task(self, task_id, approved_by="human_researcher"):
        """Approve a reviewed task and mark it completed."""

        now = self._now()

        with self.store.transaction() as state:
            task = state["tasks"].get(task_id)

            if task is None:
                raise KeyError(f"Task not found: {task_id}")

            if task["status"] != "requires_review":
                raise ValueError(
                    "Only tasks awaiting human review can be approved."
                )

            task["status"] = "completed"
            task["updated_at"] = now
            task["human_approval"] = {
                "approved": True,
                "approved_by": approved_by,
                "approved_at": now
            }

            state["history"].append({
                "timestamp": now,
                "event": "task_human_approved",
                "task_id": task_id,
                "approved_by": approved_by
            })

        return task
