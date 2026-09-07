"""Provider-interface abstractions per docs/ai-architecture.md.

No provider is hardcoded into domain code. Every adapter here is synchronous to
match the rest of this project's sync Django views/services (Celery already
exists for anything that needs to run in the background). The `async def`
signatures in the architecture doc describe the target shape once a real
provider/orchestrator is wired in; that wiring is still deferred.
"""

from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True)
class AIGenerationRequest:
    prompt: str
    task_type: str = ""
    context_chunks: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AIGenerationResult:
    content: str
    provider: str
    model: str
    token_usage: int = 0
    estimated_cost: float = 0.0


class AIProvider(Protocol):
    def generate(self, request: AIGenerationRequest) -> AIGenerationResult: ...


class OCRProvider(Protocol):
    def extract(self, content: bytes) -> str: ...


class EmbeddingProvider(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


@dataclass(frozen=True)
class SearchContext:
    """A SearchProvider only ever receives IDs already cleared by matter/wall/document policy."""

    organization_id: UUID
    matter_id: UUID | None
    allowed_chunk_ids: list[UUID]


class SearchProvider(Protocol):
    def search(self, query: str, context: SearchContext) -> list[UUID]: ...


class NullAIProvider:
    """Deterministic, no-network placeholder until a production provider is configured."""

    def generate(self, request: AIGenerationRequest) -> AIGenerationResult:
        if request.context_chunks:
            content = (
                "[UNVERIFIED AI DRAFT — requires attorney review] "
                f"Found {len(request.context_chunks)} authorized source reference(s) for: "
                f"{request.prompt}"
            )
        else:
            content = (
                "[UNVERIFIED AI DRAFT — requires attorney review] "
                "No authorized source content was found for this question."
            )
        return AIGenerationResult(
            content=content,
            provider="null",
            model="null-echo-v1",
            token_usage=len(request.prompt.split()),
            estimated_cost=0.0,
        )


class NullOCRProvider:
    def extract(self, content: bytes) -> str:
        return ""


class NullEmbeddingProvider:
    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(text))] for text in texts]


class NullSearchProvider:
    """Ranks only within the pre-authorized chunk IDs it is given; it can never widen scope."""

    def search(self, query: str, context: SearchContext) -> list[UUID]:
        return list(context.allowed_chunk_ids)


def get_ai_provider() -> AIProvider:
    return NullAIProvider()


def get_ocr_provider() -> OCRProvider:
    return NullOCRProvider()


def get_embedding_provider() -> EmbeddingProvider:
    return NullEmbeddingProvider()


def get_search_provider() -> SearchProvider:
    return NullSearchProvider()
