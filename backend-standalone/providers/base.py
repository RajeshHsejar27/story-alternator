"""Abstract base class and data models for AI providers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List


class ProviderStatus(str, Enum):
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    TESTING = "testing"
    ERROR = "error"
    DISABLED = "disabled"


@dataclass
class GenerationResult:
    text: str
    provider: str
    model: str
    error: Optional[str] = None
    fallback_used: bool = False


@dataclass
class ProviderConfig:
    id: str
    name: str
    type: str  # "ollama", "openrouter", "groq", "custom"
    base_url: str
    api_key: Optional[str] = None
    default_model: Optional[str] = None
    is_enabled: bool = True
    priority: int = 100
    last_tested_at: Optional[str] = None
    last_test_status: Optional[str] = None
    last_test_error: Optional[str] = None
    available_models: List[str] = field(default_factory=list)


class AIProvider(ABC):
    """Abstract base class for AI story generation providers."""

    def __init__(self, config: ProviderConfig):
        self.config = config

    @abstractmethod
    async def is_available(self) -> bool:
        """Return True if the provider is reachable and configured."""

    @abstractmethod
    async def generate(
        self, prompt: str, book_title: str = "Pride and Prejudice", model: Optional[str] = None,
        max_tokens: Optional[int] = None,
    ) -> GenerationResult:
        """Generate an alternate storyline. Returns GenerationResult."""

    @abstractmethod
    async def validate_connection(self) -> dict:
        """
        Test the provider connection.
        Returns {"valid": bool, "models": List[str], "error": Optional[str]}.
        """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Human-readable provider name."""
