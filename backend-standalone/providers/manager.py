"""AI Engine Manager — orchestrates provider fallback chain."""

import logging
from typing import List, Optional, Dict, Any
from .base import AIProvider, ProviderConfig, GenerationResult, ProviderStatus

logger = logging.getLogger(__name__)


class AIEngineManager:
    """Manages a prioritized list of AI providers with fallback."""

    def __init__(self, providers: List[AIProvider]):
        self.providers = providers
        self._by_id: Dict[str, AIProvider] = {p.config.id: p for p in providers}

    @property
    def provider_list(self) -> List[Dict[str, Any]]:
        """Return provider info for UI listing."""
        result = []
        for p in sorted(self.providers, key=lambda x: x.config.priority):
            result.append(
                {
                    "id": p.config.id,
                    "name": p.config.name,
                    "type": p.config.type,
                    "provider_name": p.provider_name,
                    "default_model": p.config.default_model,
                    "is_enabled": p.config.is_enabled,
                    "priority": p.config.priority,
                    "last_test_status": p.config.last_test_status,
                    "last_test_error": p.config.last_test_error,
                    "available_models": p.config.available_models,
                }
            )
        return result

    def get_provider(self, provider_id: str) -> Optional[AIProvider]:
        return self._by_id.get(provider_id)

    def get_enabled_providers(self) -> List[AIProvider]:
        return [p for p in self.providers if p.config.is_enabled]

    def get_default_provider(self) -> Optional[AIProvider]:
        """Return the highest-priority enabled provider."""
        enabled = self.get_enabled_providers()
        return enabled[0] if enabled else None

    def set_provider_config(self, config: ProviderConfig) -> None:
        """Add or update a provider configuration."""
        self._by_id[config.id] = None  # placeholder
        # Remove existing if present
        self.providers = [p for p in self.providers if p.config.id != config.id]

    def add_provider(self, provider: AIProvider) -> None:
        """Add a provider instance to the chain."""
        self.providers.append(provider)
        self.providers.sort(key=lambda p: p.config.priority)
        self._by_id[provider.config.id] = provider

    def remove_provider(self, provider_id: str) -> bool:
        """Remove a provider by id. Returns True if removed."""
        before = len(self.providers)
        self.providers = [p for p in self.providers if p.config.id != provider_id]
        self._by_id.pop(provider_id, None)
        return len(self.providers) < before

    async def generate(
        self,
        prompt: str,
        book_title: str = "Pride and Prejudice",
        preferred_provider_id: Optional[str] = None,
        model: Optional[str] = None,
    ) -> GenerationResult:
        """
        Generate a storyline using the best available provider.
        Order: preferred_provider_id (if enabled) → priority-ordered enabled providers → fallback.
        """
        enabled = self.get_enabled_providers()

        # If a specific provider is requested, try it first
        candidates: List[AIProvider] = []
        if preferred_provider_id:
            preferred = self.get_provider(preferred_provider_id)
            if preferred and preferred in enabled:
                candidates.append(preferred)

        # Add remaining enabled providers in priority order
        for p in enabled:
            if p not in candidates:
                candidates.append(p)

        if not candidates:
            # Last resort: try fallback if not already included
            fallback = next(
                (p for p in self.providers if isinstance(p, __import__("providers.fallback", fromlist=["RuleBasedFallbackProvider"]).RuleBasedFallbackProvider)),
                None,
            )
            if fallback:
                candidates.append(fallback)

        last_error: Optional[str] = None
        for provider in candidates:
            try:
                result = await provider.generate(prompt, book_title, model=model)
                if result.text and not result.error:
                    logger.info("Generation succeeded with provider: %s", provider.provider_name)
                    return result
                last_error = result.error or "Empty response"
                logger.warning("Provider %s failed: %s", provider.provider_name, last_error)
            except Exception as exc:
                last_error = str(exc)
                logger.exception("Provider %s raised exception: %s", provider.provider_name, exc)

        # All providers failed — return error result from the fallback if available
        fallback_provider = self.get_provider("fallback") or next(
            (p for p in self.providers if "fallback" in p.config.id.lower()), None
        )
        if fallback_provider:
            return await fallback_provider.generate(prompt, book_title, model=model)

        return GenerationResult(
            text="",
            provider="unknown",
            model="unknown",
            error=last_error or "All providers failed",
            fallback_used=True,
        )

    async def validate_provider(self, provider_id: str) -> dict:
        """Test a provider connection and update its config status."""
        provider = self.get_provider(provider_id)
        if not provider:
            return {"valid": False, "models": [], "error": "Provider not found"}

        result = await provider.validate_connection()
        provider.config.last_test_status = (
            ProviderStatus.CONNECTED if result["valid"] else ProviderStatus.ERROR
        )
        provider.config.last_test_error = result.get("error")
        provider.config.available_models = result.get("models", [])
        return result