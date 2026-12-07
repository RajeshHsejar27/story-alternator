"""OpenRouter cloud LLM provider."""

import httpx
from typing import Optional
from .base import AIProvider, ProviderConfig, GenerationResult


class OpenRouterProvider(AIProvider):
    """OpenRouter cloud inference provider (OpenAI-compatible API)."""

    @property
    def provider_name(self) -> str:
        return "OpenRouter"

    async def is_available(self) -> bool:
        if not self.config.api_key:
            return False
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(
                    f"{self.config.base_url.rstrip('/')}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.config.api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.config.default_model or "mistralai/mistral-7b-instruct",
                        "messages": [{"role": "user", "content": "ping"}],
                        "max_tokens": 5,
                    },
                )
                return resp.status_code in (200, 402)  # 402 = quota exceeded but reachable
        except Exception:
            return False

    async def generate(
        self, prompt: str, book_title: str = "Pride and Prejudice", model: Optional[str] = None,
        max_tokens: Optional[int] = None,
    ) -> GenerationResult:
        model_name = model or self.config.default_model or "mistralai/mistral-7b-instruct"
        if not self.config.api_key:
            return GenerationResult(
                text="",
                provider=self.provider_name,
                model=model_name,
                error="OpenRouter API key not configured",
            )
        try:
            async with httpx.AsyncClient(timeout=600) as client:
                resp = await client.post(
                    f"{self.config.base_url.rstrip('/')}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.config.api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model_name,
                        "messages": [
                            {
                                "role": "system",
                                "content": "You are a careful literary story analyst and writer. Follow the requested output format exactly.",
                            },
                            {
                                "role": "user",
                                "content": prompt,
                            },
                        ],
                        "max_tokens": max_tokens or 8192,
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    text = data["choices"][0]["message"]["content"].strip()
                    return GenerationResult(
                        text=text,
                        provider=self.provider_name,
                        model=model_name,
                    )
                return GenerationResult(
                    text="",
                    provider=self.provider_name,
                    model=model_name,
                    error=f"OpenRouter returned status {resp.status_code}: {resp.text[:200]}",
                )
        except Exception as exc:
            return GenerationResult(
                text="",
                provider=self.provider_name,
                model=model_name,
                error=str(exc),
            )

    async def validate_connection(self) -> dict:
        if not self.config.api_key:
            return {"valid": False, "models": [], "error": "API key not configured"}
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(
                    f"{self.config.base_url.rstrip('/')}/models",
                    headers={"Authorization": f"Bearer {self.config.api_key}"},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    models = sorted({m.get("id", "") for m in data.get("data", []) if m.get("id")})
                    return {"valid": True, "models": models, "error": None}
                return {"valid": False, "models": [], "error": f"Status {resp.status_code}"}
        except Exception as exc:
            return {"valid": False, "models": [], "error": str(exc)}
