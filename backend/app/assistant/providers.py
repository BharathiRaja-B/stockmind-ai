"""Provider-independent LLM interface with an OpenAI-compatible HTTP adapter."""
from __future__ import annotations

from dataclasses import dataclass

import httpx


class LLMProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class LLMResult:
    content: str
    provider: str
    model: str


class LLMProvider:
    name = "base"

    def generate(self, *, system_prompt: str, user_prompt: str) -> LLMResult:
        raise NotImplementedError


class OpenAICompatibleProvider(LLMProvider):
    name = "openai_compatible"

    def __init__(self, base_url: str, api_key: str, model: str, timeout_seconds: float = 45.0):
        self.base_url, self.api_key, self.model = base_url.rstrip("/"), api_key, model
        self.timeout_seconds = timeout_seconds

    def generate(self, *, system_prompt: str, user_prompt: str) -> LLMResult:
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                headers = {"Content-Type": "application/json"}
                if self.api_key:
                    headers["Authorization"] = f"Bearer {self.api_key}"
                response = client.post(
                    f"{self.base_url}/chat/completions",
                    json={"model": self.model, "temperature": 0.2, "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ]},
                    headers=headers,
                )
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
                if isinstance(content, list):
                    content = "\n".join(str(p.get("text", "")) for p in content if isinstance(p, dict))
                if not isinstance(content, str) or not content.strip():
                    raise LLMProviderError("LLM provider returned an empty response")
                return LLMResult(content.strip(), self.name, self.model)
        except LLMProviderError:
            raise
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise LLMProviderError(f"LLM provider request failed: {type(exc).__name__}") from exc
