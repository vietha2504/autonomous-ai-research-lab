
import json
import os
import tempfile

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


class StateStore:
    """Manage persistent research state using JSON files."""

    SCHEMA_VERSION = 1

    def __init__(self, project_dir):
        self.project_dir = Path(project_dir).resolve()
        self.state_file = self.project_dir / "state.json"
        self.lock_file = self.project_dir / "state.lock"

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    @contextmanager
    def _file_lock(self):
        """Prevent concurrent processes from writing simultaneously."""

        self.project_dir.mkdir(parents=True, exist_ok=True)

        with self.lock_file.open("a+b") as lock:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)

                if lock.read(1) == b"":
                    lock.write(b"\0")
                    lock.flush()

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)

                try:
                    yield
                finally:
                    lock.seek(0)
                    msvcrt.locking(
                        lock.fileno(), msvcrt.LK_UNLCK, 1
                    )
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)

                try:
                    yield
                finally:
                    fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    @staticmethod
    def _validate_state(state):
        """Validate the basic structure of a state document."""

        if not isinstance(state, dict):
            raise ValueError("State must be a JSON object.")

        required = {
            "research_id",
            "schema_version",
            "status",
            "created_at",
            "updated_at",
            "tasks",
            "workflows",
            "history"
        }

        missing = required - state.keys()

        if missing:
            raise ValueError(
                f"State file is missing fields: {sorted(missing)}"
            )

        if not isinstance(state["research_id"], str):
            raise ValueError("'research_id' must be a string.")

        if not isinstance(state["schema_version"], int):
            raise ValueError("'schema_version' must be an integer.")

        if not isinstance(state["tasks"], dict):
            raise ValueError("'tasks' must be an object.")

        if not isinstance(state["workflows"], dict):
            raise ValueError("'workflows' must be an object.")

        if not isinstance(state["history"], list):
            raise ValueError("'history' must be a list.")

    def _write_unlocked(self, state):
        """Write state through a unique temporary file."""

        self._validate_state(state)
        state["updated_at"] = self._now()

        temp_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.project_dir,
                suffix=".tmp",
                prefix="state_",
                delete=False
            ) as file:
                temp_path = Path(file.name)

                json.dump(
                    state,
                    file,
                    ensure_ascii=False,
                    indent=4
                )

                file.flush()
                os.fsync(file.fileno())

            os.replace(temp_path, self.state_file)

        finally:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink()

    def _read_unlocked(self):
        """Read and upgrade older state documents."""

        if not self.state_file.exists():
            raise FileNotFoundError(
                f"State file not found: {self.state_file}"
            )

        with self.state_file.open("r", encoding="utf-8") as file:
            state = json.load(file)

        if not isinstance(state, dict):
            raise ValueError("State must be a JSON object.")

        # Upgrade older state documents without deleting existing data.
        upgraded = False

        if "workflows" not in state:
            state["workflows"] = {}
            upgraded = True

        if "schema_version" not in state:
            state["schema_version"] = self.SCHEMA_VERSION
            upgraded = True

        if state["schema_version"] != self.SCHEMA_VERSION:
            raise ValueError(
                f"Unsupported schema version: {state['schema_version']}"
            )

        self._validate_state(state)

        if upgraded:
            self._write_unlocked(state)

        return state

    def initialize(self, research_id):
        """Create an initial state file."""

        if not isinstance(research_id, str) or not research_id.strip():
            raise ValueError("Research ID cannot be empty.")

        with self._file_lock():
            if self.state_file.exists():
                raise FileExistsError(
                    f"State file already exists: {self.state_file}"
                )

            now = self._now()

            state = {
                "research_id": research_id,
                "schema_version": self.SCHEMA_VERSION,
                "status": "planning",
                "created_at": now,
                "updated_at": now,
                "tasks": {},
                "workflows": {},
                "history": []
            }

            self._write_unlocked(state)

        return state

    def load(self):
        """Read the current research state."""

        with self._file_lock():
            return self._read_unlocked()

    def save(self, state):
        """Save a complete state document."""

        with self._file_lock():
            self._write_unlocked(state)

    @contextmanager
    def transaction(self):
        """
        Read and modify state as one locked operation.

        Changes are saved only if the operation succeeds.
        """

        with self._file_lock():
            state = self._read_unlocked()

            yield state

            self._write_unlocked(state)

    def update_task(
        self,
        task_id,
        status,
        inputs=None,
        outputs=None
    ):
        """Create or update a task and record the change."""

        with self.transaction() as state:
            now = self._now()

            task = state["tasks"].get(task_id, {
                "task_id": task_id,
                "created_at": now
            })

            task.update({
                "status": status,
                "inputs": inputs if inputs is not None else {},
                "outputs": outputs if outputs is not None else {},
                "updated_at": now
            })

            state["tasks"][task_id] = task

            state["history"].append({
                "timestamp": now,
                "event": "task_updated",
                "task_id": task_id,
                "status": status
            })

        return task
