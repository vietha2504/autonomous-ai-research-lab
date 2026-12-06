"""Minimal policy gate for sending research content to AI providers."""


class GovernanceGate:
    """Fail closed when data classification or sensitive-data approval is missing."""

    ALLOWED_CLASSIFICATIONS = frozenset({
        "public", "internal", "confidential", "restricted"
    })
    SENSITIVE_CLASSIFICATIONS = frozenset({"confidential", "restricted"})

    @classmethod
    def authorize(
        cls,
        data_classification,
        external_ai_authorized=False,
        privacy_basis_confirmed=False
    ):
        """Validate whether content may be sent to an external AI provider."""

        if (
            not isinstance(data_classification, str)
            or data_classification not in cls.ALLOWED_CLASSIFICATIONS
        ):
            raise PermissionError(
                "A valid data classification is required before using external AI."
            )

        if data_classification in cls.SENSITIVE_CLASSIFICATIONS:
            if external_ai_authorized is not True:
                raise PermissionError(
                    "External AI use has not been explicitly authorized."
                )
            if privacy_basis_confirmed is not True:
                raise PermissionError(
                    "The applicable privacy and legal basis has not been confirmed."
                )

        return data_classification
