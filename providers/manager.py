from providers.base import ProviderResponse


from governance import GovernanceGate


class ProviderSwitchApprovalRequired(RuntimeError):
    """Raised when switching AI providers requires human approval."""


class ProviderManager:
    """Coordinate AI providers with human-controlled fallback."""

    def __init__(self, primary_provider, fallback_provider=None):
        self.primary_provider = primary_provider
        self.fallback_provider = fallback_provider
        self._fallback_approved = False
        self.last_primary_error = None

    def approve_fallback(self):
        """Explicitly authorize one fallback attempt."""

        if self.fallback_provider is None:
            raise RuntimeError("No fallback provider is configured.")

        self._fallback_approved = True
        return True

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
        """Generate a response using the primary provider."""

        GovernanceGate.authorize(
            data_classification,
            external_ai_authorized=external_ai_authorized,
            privacy_basis_confirmed=privacy_basis_confirmed
        )

        try:
            result = self.primary_provider.generate(
                prompt=prompt,
                model=model,
                system_instruction=system_instruction,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                data_classification=data_classification,
                external_ai_authorized=external_ai_authorized,
                privacy_basis_confirmed=privacy_basis_confirmed
            )

            self.last_primary_error = None
            return result

        except RuntimeError as exc:
            self.last_primary_error = str(exc)

            if self.fallback_provider is None:
                raise

            if not self._fallback_approved:
                raise ProviderSwitchApprovalRequired(
                    "Primary provider failed. Human approval is required "
                    "before switching to the fallback provider."
                ) from None

            # Consume approval: each fallback attempt needs authorization.
            self._fallback_approved = False

            return self.fallback_provider.generate(
                prompt=prompt,
                model=model,
                system_instruction=system_instruction,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                data_classification=data_classification,
                external_ai_authorized=external_ai_authorized,
                privacy_basis_confirmed=privacy_basis_confirmed
            )
