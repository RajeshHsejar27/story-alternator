import os
import logging
from typing import Optional
from dotenv import load_dotenv
from providers.base import ProviderConfig, GenerationResult
from providers.ollama import OllamaProvider
from providers.openrouter import OpenRouterProvider
from providers.groq import GroqProvider
from providers.fallback import RuleBasedFallbackProvider
from providers.manager import AIEngineManager

load_dotenv()

logger = logging.getLogger(__name__)

# Backward-compatible async function used by main.py
_manager: Optional[AIEngineManager] = None


def _build_manager_from_env() -> AIEngineManager:
    """Build an AIEngineManager from environment variables and defaults."""
    providers = []

    ollama_url = os.environ.get("OLLAMA_URL", "http://localhost:11434/api/generate")
    ollama_model = os.environ.get("OLLAMA_MODEL", "mistral")
    providers.append(
        OllamaProvider(
            ProviderConfig(
                id="ollama",
                name="Local Ollama",
                type="ollama",
                base_url=ollama_url,
                default_model=ollama_model,
                is_enabled=True,
                priority=10,
            )
        )
    )

    openrouter_key = os.environ.get("OPENROUTER_API_KEY", "")
    openrouter_base = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    openrouter_model = os.environ.get("OPENROUTER_MODEL", "mistralai/mistral-7b-instruct")
    if openrouter_key:
        providers.append(
            OpenRouterProvider(
                ProviderConfig(
                    id="openrouter",
                    name="OpenRouter",
                    type="openrouter",
                    base_url=openrouter_base,
                    api_key=openrouter_key,
                    default_model=openrouter_model,
                    is_enabled=True,
                    priority=50,
                )
            )
        )

    groq_key = os.environ.get("GROQ_API_KEY", "")
    groq_model = os.environ.get("GROQ_MODEL", "llama3-8b-8192")
    if groq_key:
        providers.append(
            GroqProvider(
                ProviderConfig(
                    id="groq",
                    name="Groq",
                    type="groq",
                    base_url="https://api.groq.com/openai/v1",
                    api_key=groq_key,
                    default_model=groq_model,
                    is_enabled=True,
                    priority=60,
                )
            )
        )

    # Always add fallback last
    providers.append(
        RuleBasedFallbackProvider(
            ProviderConfig(
                id="fallback",
                name="Offline Fallback",
                type="fallback",
                base_url="",
                default_model="rule-based-fallback",
                is_enabled=True,
                priority=999,
            )
        )
    )

    return AIEngineManager(providers)


def get_manager() -> AIEngineManager:
    global _manager
    if _manager is None:
        _manager = _build_manager_from_env()
    return _manager


async def generate_alternate_storyline(
    prompt: str,
    book_title: str = "Pride and Prejudice",
    provider_id: Optional[str] = None,
    model: Optional[str] = None,
) -> GenerationResult:
    """Generate an alternate storyline using the provider chain.

    Returns the full GenerationResult including which provider was used.
    """
    manager = get_manager()
    result = await manager.generate(
        prompt=prompt,
        book_title=book_title,
        preferred_provider_id=provider_id,
        model=model,
    )
    if result.error:
        logger.warning("Generation used fallback or had errors: %s", result.error)
    return result
