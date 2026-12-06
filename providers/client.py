from providers.manager import ProviderManager
from providers.usage import UsageTracker
from providers.base import ProviderResponse
from governance import GovernanceGate


class AIClient:
    """Unified interface for AI generation and usage tracking."""

    def __init__(
        self,
        provider_manager: ProviderManager,
        usage_tracker: UsageTracker | None = None,
        input_cost_per_million=None,
        output_cost_per_million=None
    ):
        self.provider_manager = provider_manager
        self.usage_tracker = usage_tracker or UsageTracker()
        self.input_cost_per_million = input_cost_per_million
        self.output_cost_per_million = output_cost_per_million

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
        """Generate a response and record its usage."""

        GovernanceGate.authorize(
            data_classification,
            external_ai_authorized=external_ai_authorized,
            privacy_basis_confirmed=privacy_basis_confirmed
        )

        result = self.provider_manager.generate(
            prompt=prompt,
            model=model,
            system_instruction=system_instruction,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            data_classification=data_classification,
            external_ai_authorized=external_ai_authorized,
            privacy_basis_confirmed=privacy_basis_confirmed
        )

        self.usage_tracker.record(
            provider=result.provider,
            model=result.model,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            input_cost_per_million=self.input_cost_per_million,
            output_cost_per_million=self.output_cost_per_million
        )

        return result
