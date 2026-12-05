
from datetime import datetime, timezone
from uuid import uuid4

from state_store import StateStore
from storage_interface import StorageInterface


class WorkflowEngine:
    """Create, persist, and coordinate research workflows."""

    def __init__(
        self,
        project_dir,
        store: StorageInterface | None = None
    ):
        self.store = store if store is not None else StateStore(project_dir)

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    def create_workflow(self, workflow_name, steps):
        """Create a workflow and all its tasks in one transaction."""

        if not isinstance(workflow_name, str) or not workflow_name.strip():
            raise ValueError("Workflow name cannot be empty.")

        if not isinstance(steps, list):
            raise ValueError("Steps must be a list.")

        # Validate all steps before changing persistent state.
        validated_steps = []

        for index, step in enumerate(steps):
            if not isinstance(step, dict):
                raise ValueError(f"Step {index} must be an object.")

            title = step.get("title")

            if not isinstance(title, str) or not title.strip():
                raise ValueError(f"Step {index} needs a valid title.")

            dependencies = step.get("depends_on", [])

            if not isinstance(dependencies, list):
                raise ValueError(
                    f"Dependencies in step {index} must be a list."
                )

            if len(dependencies) != len(set(dependencies)):
                raise ValueError(
                    f"Duplicate dependencies in step {index}."
                )

            for dependency in dependencies:
                if (
                    isinstance(dependency, bool)
                    or not isinstance(dependency, int)
                    or dependency < 0
                    or dependency >= index
                ):
                    raise ValueError(
                        f"Invalid dependency in step {index}."
                    )

            approval = step.get("requires_approval", False)

            if not isinstance(approval, bool):
                raise ValueError(
                    f"requires_approval in step {index} must be boolean."
                )

            validated_steps.append({
                "title": title.strip(),
                "description": step.get("description", ""),
                "depends_on": dependencies,
                "requires_approval": approval,
                "assigned_agent": step.get("assigned_agent"),
                "priority": step.get("priority", "normal")
            })

        now = self._now()
        workflow_id = f"workflow_{uuid4().hex}"

        workflow = {
            "workflow_id": workflow_id,
            "workflow_name": workflow_name.strip(),
            "status": "pending",
            "created_at": now,
            "updated_at": now,
            "approved_steps": [],
            "steps": []
        }

        with self.store.transaction() as state:
            for index, definition in enumerate(validated_steps):
                task_id = f"task_{uuid4().hex}"

                task = {
                    "task_id": task_id,
                    "title": definition["title"],
                    "description": definition["description"],
                    "assigned_agent": definition["assigned_agent"],
                    "priority": definition["priority"],
                    "status": "pending",
                    "inputs": {
                        "workflow_id": workflow_id,
                        "step_index": index
                    },
                    "outputs": {},
                    "created_at": now,
                    "updated_at": now
                }

                state["tasks"][task_id] = task

                workflow["steps"].append({
                    "step_index": index,
                    "task_id": task_id,
                    "depends_on": definition["depends_on"],
                    "requires_approval": definition["requires_approval"]
                })

                state["history"].append({
                    "timestamp": now,
                    "event": "task_created",
                    "task_id": task_id,
                    "status": "pending",
                    "workflow_id": workflow_id
                })

            state["workflows"][workflow_id] = workflow

            state["history"].append({
                "timestamp": now,
                "event": "workflow_created",
                "workflow_id": workflow_id,
                "workflow_name": workflow_name.strip()
            })

        return workflow

    def get_workflow(self, workflow_id):
        """Retrieve a persisted workflow by ID."""

        state = self.store.load()
        workflow = state["workflows"].get(workflow_id)

        if workflow is None:
            raise KeyError(f"Workflow not found: {workflow_id}")

        return workflow

    def list_workflows(self):
        """List all persisted workflows."""

        state = self.store.load()
        return list(state["workflows"].values())

    def get_ready_steps(self, workflow):
        """Return pending steps whose dependencies are completed."""

        state = self.store.load()
        ready_steps = []

        for step in workflow["steps"]:
            task = state["tasks"].get(step["task_id"])

            if task is None:
                raise ValueError(
                    f"Task missing from state: {step['task_id']}"
                )

            if task["status"] != "pending":
                continue

            dependencies_completed = all(
                state["tasks"].get(
                    workflow["steps"][dependency]["task_id"], {}
                ).get("status") == "completed"
                for dependency in step["depends_on"]
            )

            if dependencies_completed:
                ready_steps.append(step)

        return ready_steps

    def approve_step(self, workflow_id, step_index):
        """Persist human approval for a workflow step."""

        now = self._now()

        with self.store.transaction() as state:
            workflow = state["workflows"].get(workflow_id)

            if workflow is None:
                raise KeyError(f"Workflow not found: {workflow_id}")

            if (
                isinstance(step_index, bool)
                or not isinstance(step_index, int)
                or not 0 <= step_index < len(workflow["steps"])
            ):
                raise IndexError("Invalid workflow step index.")

            step = workflow["steps"][step_index]

            if not step["requires_approval"]:
                raise ValueError(
                    "This step does not require approval."
                )

            approvals = workflow["approved_steps"]

            if step_index not in approvals:
                approvals.append(step_index)
                workflow["updated_at"] = now

                state["history"].append({
                    "timestamp": now,
                    "event": "workflow_step_approved",
                    "workflow_id": workflow_id,
                    "step_index": step_index,
                    "task_id": step["task_id"]
                })

        return True

    def can_execute(self, workflow_id, step_index):
        """Check dependencies and human approval before execution."""

        workflow = self.get_workflow(workflow_id)

        if (
            isinstance(step_index, bool)
            or not isinstance(step_index, int)
            or not 0 <= step_index < len(workflow["steps"])
        ):
            raise IndexError("Invalid workflow step index.")

        step = workflow["steps"][step_index]

        if step not in self.get_ready_steps(workflow):
            return False

        if step["requires_approval"]:
            return step_index in workflow["approved_steps"]

        return True

    def get_progress(self, workflow_id):
        """Calculate completion percentage from persisted task states."""

        workflow = self.get_workflow(workflow_id)
        state = self.store.load()

        total = len(workflow["steps"])

        if total == 0:
            return 100.0

        completed = sum(
            state["tasks"][step["task_id"]]["status"] == "completed"
            for step in workflow["steps"]
        )

        return round(completed / total * 100, 2)
