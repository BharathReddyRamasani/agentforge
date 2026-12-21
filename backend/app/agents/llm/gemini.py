"""Google Gemini provider (generative-language REST API)."""

import httpx

from app.agents.llm.base import BaseLLMProvider, LLMAuthError, LLMAPIError
from app.agents.llm.http import post_json
from app.agents.llm.model_registry import PROVIDERS, resolve_capability
from app.core.config import settings


class GeminiProvider(BaseLLMProvider):
    name = "gemini"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        super().__init__()
        cfg = PROVIDERS[self.name]
        self.base_url = cfg.default_base_url
        self.api_key = api_key or settings.gemini_api_key or settings.llm_api_key
        self.model = model or settings.llm_model or cfg.default_model
        self.capability = resolve_capability(self.name, self.model)
        self.supports_structured_output = self.capability.structured_output
        self.supports_streaming = self.capability.streaming
        self._transport = transport
        self._json_mode = False

    def complete_json(self, system, payload, schema, task_name, max_retries=2, *, recover_length=False):
        self._json_mode = True
        try:
            return super().complete_json(system, payload, schema, task_name, max_retries=max_retries, recover_length=recover_length)
        finally:
            self._json_mode = False

    def complete(
        self,
        system: str,
        user: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
        timeout: float | None = None,
    ) -> str:
        if not self.api_key:
            raise LLMAuthError(
                f"{self.name}: missing API key — set GEMINI_API_KEY",
                provider=self.name, model=self.model,
            )
        temperature, max_tokens, timeout = self._defaults(temperature, max_tokens, timeout)
        gen_config: dict = {"temperature": temperature, "maxOutputTokens": max_tokens}
        if self._json_mode:
            gen_config["responseMimeType"] = "application/json"
        client = httpx.Client(transport=self._transport, timeout=timeout) if self._transport else None
        try:
            data = post_json(
                f"{self.base_url}/v1beta/models/{self.model}:generateContent",
                headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key},
                payload={
                    "system_instruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": user}]}],
                    "generationConfig": gen_config,
                },
                timeout=timeout, max_retries=settings.llm_max_retries,
                provider=self.name, model=self.model, client=client,
            )
        finally:
            if client is not None:
                client.close()
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMAPIError(
                f"{self.name}: malformed response", provider=self.name, model=self.model,
                details={"error": str(exc)[:200]},
            ) from exc
        usage = data.get("usageMetadata", {}) or {}
        self.last_usage = {
            "provider": self.name, "model": self.model,
            "finish_reason": data["candidates"][0].get("finishReason", "unknown"),
            "prompt_tokens": usage.get("promptTokenCount", 0),
            "completion_tokens": usage.get("candidatesTokenCount", 0),
            "tokens": usage.get("totalTokenCount", 0),
        }
        return text
