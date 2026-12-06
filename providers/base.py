from dataclasses import dataclass
from typing import Protocol


@dataclass
class ProviderResponse:
    """Standardized response returned by an AI provider."""

    text: str
    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    finish_reason: str | None = None


class AIProvider(Protocol):
    """Common interface for all AI provider integrations."""

    def generate(
        self,
        prompt: str,
        model: str,
        system_instruction: str | None = None,
        temperature: float = 0.2,
        max_output_tokens: int = 4096,
        data_classification: str | None = None,
        external_ai_authorized: bool = False,
        privacy_basis_confirmed: bool = False
    ) -> ProviderResponse:
        ...
