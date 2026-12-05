from providers.base import ProviderResponse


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
        max_output_tokens: int = 4096
    ) -> ProviderResponse:
        """Generate a response using the primary provider."""

        try:
            result = self.primary_provider.generate(
                prompt=prompt,
                model=model,
                system_instruction=system_instruction,
                temperature=temperature,
                max_output_tokens=max_output_tokens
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
                max_output_tokens=max_output_tokens
            )
