from abc import ABC, abstractmethod
from collections.abc import AsyncIterator


class LLMProvider(ABC):
    """Common interface so the rest of the app never imports a vendor SDK directly.

    Swapping OpenAI <-> Anthropic <-> OpenRouter is a config change, not a code change.
    """

    @abstractmethod
    async def complete(self, system_prompt: str, messages: list[dict[str, str]]) -> str:
        """Return a full completion (used by agent nodes that need a single answer)."""

    @abstractmethod
    async def stream(
        self, system_prompt: str, messages: list[dict[str, str]]
    ) -> AsyncIterator[str]:
        """Yield text chunks (used by the chat endpoint for token streaming)."""


class EmbeddingProvider(ABC):
    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding vector per input text."""
