import httpx

from config.settings import settings
from providers.base import ProviderResponse
from governance import GovernanceGate


class GeminiProvider:
    """Connect to Google Gemini through its REST API."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(self, api_key=None, timeout=60.0):
        self.api_key = api_key or settings.google_api_key
        self.timeout = timeout

        if not self.api_key:
            raise RuntimeError(
                "Gemini API key is missing. Configure GOOGLE_API_KEY in .env."
            )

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

        GovernanceGate.authorize(
            data_classification,
            external_ai_authorized=external_ai_authorized,
            privacy_basis_confirmed=privacy_basis_confirmed
        )

        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Prompt cannot be empty.")

        if not isinstance(model, str) or not model.strip():
            raise ValueError("Model name cannot be empty.")

        if not 0 <= temperature <= 2:
            raise ValueError("Temperature must be between 0 and 2.")

        if max_output_tokens <= 0:
            raise ValueError("max_output_tokens must be positive.")

        url = f"{self.BASE_URL}/{model}:generateContent"

        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}]
                }
            ],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_output_tokens
            }
        }

        if system_instruction:
            payload["systemInstruction"] = {
                "parts": [{"text": system_instruction}]
            }

        headers = {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json"
        }

        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    url,
                    headers=headers,
                    json=payload
                )
                response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Gemini API returned HTTP {exc.response.status_code}."
            ) from None

        except httpx.RequestError as exc:
            raise RuntimeError(
                f"Gemini network request failed: {type(exc).__name__}."
            ) from None

        try:
            data = response.json()
        except ValueError:
            raise RuntimeError("Gemini returned invalid JSON.") from None

        candidates = data.get("candidates", [])

        if not candidates:
            raise RuntimeError(
                "Gemini returned no candidates. The response may have "
                "been blocked or stopped before generating content."
            )

        candidate = candidates[0]
        content = candidate.get("content", {})
        parts = content.get("parts", [])

        generated_text = "".join(
            part.get("text", "")
            for part in parts
            if isinstance(part, dict)
        )

        if not generated_text:
            raise RuntimeError("Gemini returned no text content.")

        usage = data.get("usageMetadata", {})

        return ProviderResponse(
            text=generated_text,
            provider="gemini",
            model=model,
            input_tokens=usage.get("promptTokenCount"),
            output_tokens=usage.get("candidatesTokenCount"),
            finish_reason=candidate.get("finishReason")
        )
