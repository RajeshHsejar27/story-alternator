"""Smart rule-based offline fallback provider."""

import hashlib
from typing import Optional
from .base import AIProvider, ProviderConfig, GenerationResult


class RuleBasedFallbackProvider(AIProvider):
    """Offline rule-based fallback that generates a coherent alternate storyline
    without any external API or model dependency."""

    @property
    def provider_name(self) -> str:
        return "Offline Fallback"

    async def is_available(self) -> bool:
        return True  # Always available

    async def generate(
        self, prompt: str, book_title: str = "Pride and Prejudice", model: Optional[str] = None,
        max_tokens: Optional[int] = None,
    ) -> GenerationResult:
        # Deterministic-ish variation based on prompt hash
        seed = hashlib.md5(f"{book_title}:{prompt}".encode()).hexdigest()[:8]
        tones = [
            "with unyielding determination",
            "with quiet melancholy",
            "with biting irony",
            "with hopeful resolve",
            "with restless longing",
        ]
        tone = tones[int(seed[:2], 16) % len(tones)]

        return GenerationResult(
            text=(
                f"The atmosphere shifted dramatically as the pivot unfolded: '{prompt}'.\n\n"
                f"In this alternate timeline of {book_title}, the characters confronted their choices "
                f"{tone}. The silence in the drawing-room gave way to a newfound understanding, "
                f"challenging long-held prejudices and unspoken pride.\n\n"
                f"As dusk fell over the estate, the consequences of this fateful decision resonated "
                f"throughout the entire narrative, setting into motion a series of events that forever "
                f"altered the destiny of everyone involved."
            ),
            provider=self.provider_name,
            model="rule-based-fallback",
            fallback_used=True,
        )

    async def validate_connection(self) -> dict:
        return {"valid": True, "models": ["rule-based-fallback"], "error": None}
