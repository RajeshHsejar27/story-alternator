"""Ollama local LLM provider."""

import httpx
from typing import Optional
from .base import AIProvider, ProviderConfig, GenerationResult, ProviderStatus


class OllamaProvider(AIProvider):
    """Local Ollama inference provider."""

    @property
    def provider_name(self) -> str:
        return "Ollama (Local)"

    async def is_available(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.post(
                    self.config.base_url,
                    json={
                        "model": self.config.default_model or "mistral",
                        "prompt": "ping",
                        "stream": False,
                    },
                )
                return resp.status_code == 200
        except Exception:
            return False

    async def generate(
        self, prompt: str, book_title: str = "Pride and Prejudice", model: Optional[str] = None,
        max_tokens: Optional[int] = None,
    ) -> GenerationResult:
        model_name = model or self.config.default_model or "mistral"
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(900.0, connect=5.0), trust_env=False) as client:
                resp = await client.post(
                    self.config.base_url,
                    json={
                        "model": model_name,
                        "options": {"num_predict": max_tokens or 8192},
                        "prompt": prompt,
                        "stream": False,
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    text = data.get("response", "").strip()
                    if text:
                        return GenerationResult(
                            text=text,
                            provider=self.provider_name,
                            model=model_name,
                        )
                return GenerationResult(
                    text="",
                    provider=self.provider_name,
                    model=model_name,
                    error=f"Ollama returned status {resp.status_code}",
                )
        except Exception as exc:
            return GenerationResult(
                text="",
                provider=self.provider_name,
                model=model_name,
                error=str(exc),
            )

    async def validate_connection(self) -> dict:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                # List available models
                resp = await client.get(self.config.base_url.replace("/api/generate", "/api/tags"))
                if resp.status_code == 200:
                    data = resp.json()
                    models = [m.get("name", "") for m in data.get("models", [])]
                    return {"valid": True, "models": models, "error": None}
                return {"valid": False, "models": [], "error": f"Status {resp.status_code}"}
        except Exception as exc:
            return {"valid": False, "models": [], "error": str(exc)}
