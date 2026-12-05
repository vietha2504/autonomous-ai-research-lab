from datetime import datetime, timezone
from uuid import uuid4
from pathlib import Path

from state_store import StateStore


class ResearchMemory:
    """Manage project memory and human-approved shared knowledge."""

    PROJECT_EVENTS = {
        "knowledge_proposed",
        "knowledge_revised",
        "knowledge_approved"
    }

    SHARED_EVENTS = {
        "knowledge_promoted",
        "shared_knowledge_revised",
        "shared_knowledge_retracted"
    }

    def __init__(self, project_dir, shared_dir="knowledge_base"):
        self.project_store = StateStore(project_dir)

        self.shared_dir = Path(shared_dir)
        self.shared_store = StateStore(self.shared_dir)

        # Initialize the shared knowledge store only when it does not exist.
        if not self.shared_store.state_file.exists():
            self.shared_store.initialize("shared_knowledge_base")

        # Require an initialized project store.
        if not self.project_store.state_file.exists():
            raise FileNotFoundError(
                "Project State Store must be initialized first."
            )

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _validate_text(value, field):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} cannot be empty.")

    @staticmethod
    def _knowledge_events(store, event_names, knowledge_id=None):
        state = store.load()
        records = []

        for event in state["history"]:
            if event.get("event") not in event_names:
                continue

            if knowledge_id is not None:
                if event.get("knowledge_id") != knowledge_id:
                    continue

            record = event.get("record")

            if record is not None:
                records.append(record)

        return records

    def propose(
        self,
        title,
        content,
        source,
        evidence,
        limitations=None
    ):
        """Propose a new project-specific knowledge record."""

        self._validate_text(title, "Title")
        self._validate_text(content, "Content")
        self._validate_text(source, "Source")

        if not isinstance(evidence, list) or not evidence:
            raise ValueError("At least one evidence reference is required.")

        now = self._now()
        knowledge_id = f"knowledge_{uuid4().hex}"

        record = {
            "knowledge_id": knowledge_id,
            "title": title.strip(),
            "content": content.strip(),
            "source": source,
            "evidence": evidence,
            "limitations": limitations or [],
            "verification_status": "Proposed",
            "version": 1,
            "created_at": now,
            "updated_at": now,
            "approved_by": None
        }

        with self.project_store.transaction() as state:
            state["history"].append({
                "timestamp": now,
                "event": "knowledge_proposed",
                "knowledge_id": knowledge_id,
                "record": record
            })

        return record

    def get_project_versions(self, knowledge_id):
        """Retrieve all immutable versions of project knowledge."""

        records = self._knowledge_events(
            self.project_store,
            self.PROJECT_EVENTS,
            knowledge_id
        )

        return sorted(records, key=lambda item: item["version"])

    def revise(
        self,
        knowledge_id,
        content,
        source,
        evidence,
        limitations=None
    ):
        """Create a new version without modifying previous versions."""

        self._validate_text(content, "Content")
        self._validate_text(source, "Source")

        if not isinstance(evidence, list) or not evidence:
            raise ValueError("Evidence references are required.")

        versions = self.get_project_versions(knowledge_id)

        if not versions:
            raise KeyError(f"Knowledge not found: {knowledge_id}")

        previous = versions[-1]

        if previous["verification_status"] == "Retracted":
            raise ValueError("Retracted knowledge cannot be revised.")

        now = self._now()

        record = {
            **previous,
            "content": content.strip(),
            "source": source,
            "evidence": evidence,
            "limitations": limitations or [],
            "verification_status": "Proposed",
            "version": previous["version"] + 1,
            "updated_at": now,
            "approved_by": None
        }

        with self.project_store.transaction() as state:
            state["history"].append({
                "timestamp": now,
                "event": "knowledge_revised",
                "knowledge_id": knowledge_id,
                "record": record
            })

        return record

    def approve(self, knowledge_id, approved_by):
        """Create a new Verified version after human approval."""

        self._validate_text(approved_by, "Approver")

        versions = self.get_project_versions(knowledge_id)

        if not versions:
            raise KeyError(f"Knowledge not found: {knowledge_id}")

        previous = versions[-1]

        if previous["verification_status"] != "Proposed":
            raise ValueError("Only Proposed knowledge can be approved.")

        now = self._now()

        record = {
            **previous,
            "verification_status": "Verified",
            "version": previous["version"] + 1,
            "updated_at": now,
            "approved_by": approved_by
        }

        with self.project_store.transaction() as state:
            state["history"].append({
                "timestamp": now,
                "event": "knowledge_approved",
                "knowledge_id": knowledge_id,
                "record": record
            })

        return record

    def promote_to_shared(self, knowledge_id, approved_by):
        """Copy approved project knowledge into the shared knowledge base."""

        self._validate_text(approved_by, "Approver")

        versions = self.get_project_versions(knowledge_id)

        if not versions:
            raise KeyError(f"Knowledge not found: {knowledge_id}")

        latest = versions[-1]

        if latest["verification_status"] != "Verified":
            raise PermissionError(
                "Only Verified project knowledge can be shared."
            )

        now = self._now()
        shared_id = f"shared_{uuid4().hex}"

        shared_record = {
            **latest,
            "knowledge_id": shared_id,
            "origin_knowledge_id": knowledge_id,
            "verification_status": "Verified",
            "version": 1,
            "created_at": now,
            "updated_at": now,
            "approved_by": approved_by
        }

        with self.shared_store.transaction() as state:
            state["history"].append({
                "timestamp": now,
                "event": "knowledge_promoted",
                "knowledge_id": shared_id,
                "record": shared_record
            })

        return shared_record

    def get_shared_knowledge(self, knowledge_id=None):
        """Retrieve shared knowledge records and their versions."""

        return self._knowledge_events(
            self.shared_store,
            self.SHARED_EVENTS,
            knowledge_id
        )
