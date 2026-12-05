from typing import Any, ContextManager, Protocol


class StorageInterface(Protocol):
    """Common interface for research state storage."""

    def initialize(self, research_id: str) -> dict[str, Any]:
        ...

    def load(self) -> dict[str, Any]:
        ...

    def save(self, state: dict[str, Any]) -> None:
        ...

    def transaction(self) -> ContextManager[dict[str, Any]]:
        ...
from typing import Any, ContextManager, Protocol


class StorageInterface(Protocol):
    """Common interface for research state storage."""

    def initialize(self, research_id: str) -> dict[str, Any]:
        ...

    def load(self) -> dict[str, Any]:
        ...

    def save(self, state: dict[str, Any]) -> None:
        ...

    def transaction(self) -> ContextManager[dict[str, Any]]:
        ...