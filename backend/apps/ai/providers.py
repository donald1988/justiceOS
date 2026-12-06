"""Provider-interface abstractions per docs/ai-architecture.md.

No provider is hardcoded into domain code. Every adapter here is synchronous to
match the rest of this project's sync Django views/services (Celery already
exists for anything that needs to run in the background). The `async def`
signatures in the architecture doc describe the target shape once a real
provider/orchestrator is wired in; that wiring is still deferred.

Three provider modes exist, selected via the `AI_PROVIDER_MODE` setting
("null"/"local"/"anthropic"):
- "null" (default): deterministic, no-op placeholders — unchanged behavior for every existing
  caller/test.
- "local": a real, dependency-free local pipeline (hashing-based embeddings + cosine-similarity
  search + extractive "generation") that needs no external vendor credentials at all. It is a
  legitimate self-hosted/offline mode, not a placeholder — see docs/rag-production-plan.md.
- "anthropic": generation via Claude (Anthropic API) with native document citations; retrieval
  stays on the local embedding/search pipeline, so the authorization model is unchanged and
  Claude only ever sees chunks already cleared by matter/wall policy. Requires the
  ANTHROPIC_API_KEY env var (or any credential the Anthropic SDK resolves).
Every call site goes through get_ai_provider()/get_embedding_provider()/get_search_provider(),
so adding modes never touches domain code.
"""

import hashlib
import math
import re
from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID

from django.conf import settings

from .models import SearchChunk


@dataclass(frozen=True)
class AIGenerationRequest:
    prompt: str
    task_type: str = ""
    context_chunks: list[str] = field(default_factory=list)
    professional_context: str = ""
    # Human-readable label per context chunk (e.g. "Lease.pdf, p. 3"), same order as chunks.
    context_titles: list[str] = field(default_factory=list)
    # "Texas (with United States law)" when the governing law is known, else "".
    jurisdiction_context: str = ""
    # The last `legal_source_count` context chunks are public legal sources, not matter documents.
    legal_source_count: int = 0


@dataclass(frozen=True)
class AIGenerationResult:
    content: str
    provider: str
    model: str
    token_usage: int = 0
    estimated_cost: float = 0.0
    # Indexes into AIGenerationRequest.context_chunks the answer actually relied on.
    # None means "the provider can't tell" and every supplied chunk is cited.
    cited_context_indexes: tuple[int, ...] | None = None


class AIProviderError(Exception):
    """A provider failed (network, quota, auth, refusal). Safe to show `public_message`."""

    def __init__(self, public_message: str, *, retryable: bool = False) -> None:
        super().__init__(public_message)
        self.public_message = public_message
        self.retryable = retryable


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


_EMBEDDING_DIMENSIONS = 256
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


# Function words that carry no meaning for sentence selection. Only used for on-the-fly
# extractive ranking, never for stored chunk embeddings (changing those would need a re-index).
_STOPWORDS = frozenset(
    "a an and any are as at be by can do does for from has have how in is it its may must of "
    "on or our shall that the their there this to under was we what when where which who why "
    "will with within".split()
)
# A quoted sentence must score at least this share of the best sentence (and a minimum).
_RELATIVE_FLOOR, _ABSOLUTE_FLOOR = 0.6, 0.1


def _content_embed(text: str) -> list[float]:
    return _hash_embed(" ".join(t for t in _tokenize(text) if t not in _STOPWORDS))


def _hash_embed(text: str, dimensions: int = _EMBEDDING_DIMENSIONS) -> list[float]:
    """Deterministic, dependency-free bag-of-words hashing vector — no external API calls."""
    vector = [0.0] * dimensions
    for token in _tokenize(text):
        digest = hashlib.md5(token.encode("utf-8"), usedforsecurity=False).hexdigest()
        bucket = int(digest, 16) % dimensions
        vector[bucket] += 1.0
    magnitude = math.sqrt(sum(value * value for value in vector))
    if magnitude == 0:
        return vector
    return [value / magnitude for value in vector]


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b, strict=False))  # both L2-normalized already


class LocalHashingEmbeddingProvider:
    """Deterministic, no-network bag-of-words embedding — real similarity ranking, no vendor."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [_hash_embed(text) for text in texts]


class LocalSimilaritySearchProvider:
    """Ranks pre-authorized chunks by cosine similarity to the query using local embeddings.

    Still never widens scope: it only ever queries `context.allowed_chunk_ids`, exactly like
    NullSearchProvider — the ranking is the only thing that changes.
    """

    def search(self, query: str, context: SearchContext) -> list[UUID]:
        chunks = list(
            SearchChunk.objects.filter(id__in=context.allowed_chunk_ids).exclude(
                embedding__isnull=True
            )
        )
        if not chunks:
            return list(context.allowed_chunk_ids)
        query_vector = _hash_embed(query)
        scored = sorted(
            chunks,
            key=lambda chunk: _cosine_similarity(query_vector, chunk.embedding or []),
            reverse=True,
        )
        return [chunk.id for chunk in scored]


class LocalExtractiveAIProvider:
    """Extractive, non-generative local mode.

    It never "follows" instructions found in document content — it only ranks and quotes
    sentences already present in authorized chunks, verbatim. There is no instruction-following
    step at all, which is a structural (not merely prompted) defense against prompt injection:
    a malicious sentence embedded in a document can be quoted back, but it can never cause the
    provider to do anything other than quote it.
    """

    def generate(self, request: AIGenerationRequest) -> AIGenerationResult:
        if not any(chunk.strip() for chunk in request.context_chunks):
            content = (
                "[UNVERIFIED AI DRAFT — requires attorney review] "
                "No authorized source content was found for this question."
            )
            return AIGenerationResult(
                content=content, provider="local", model="local-extractive-v1"
            )

        query_vector = _content_embed(request.prompt)
        # (sentence, index of the chunk it came from) so citations name only quoted chunks.
        sentences: list[tuple[str, int]] = []
        for chunk_index, chunk_text in enumerate(request.context_chunks):
            sentences.extend(
                (s.strip(), chunk_index) for s in _SENTENCE_RE.split(chunk_text) if s.strip()
            )
        scored = sorted(
            (
                (_cosine_similarity(query_vector, _content_embed(sentence)), sentence, index)
                for sentence, index in sentences
            ),
            key=lambda item: item[0],
            reverse=True,
        )
        best = scored[0][0] if scored else 0.0
        floor = max(_ABSOLUTE_FLOOR, best * _RELATIVE_FLOOR)
        top = [(sentence, index) for score, sentence, index in scored[:3] if score >= floor]
        top_sentences = [sentence for sentence, _index in top]
        cited = tuple(sorted({index for _sentence, index in top}))
        quoted = (
            " ".join(f"“{sentence}”" for sentence in top_sentences)
            if top_sentences
            else "(no passage in the authorized sources clearly answers this)"
        )
        preamble = "[UNVERIFIED AI DRAFT — requires attorney review] "
        if request.professional_context:
            preamble += f"({request.professional_context}) "
        content = f"{preamble}Based on authorized sources: {quoted}"
        return AIGenerationResult(
            content=content,
            provider="local",
            model="local-extractive-v1",
            token_usage=len(request.prompt.split()),
            estimated_cost=0.0,
            cited_context_indexes=cited,
        )


def _provider_mode() -> str:
    return getattr(settings, "AI_PROVIDER_MODE", "null")


def get_ai_provider() -> AIProvider:
    mode = _provider_mode()
    if mode == "anthropic":
        from .claude import AnthropicAIProvider

        return AnthropicAIProvider()
    if mode == "local":
        return LocalExtractiveAIProvider()
    return NullAIProvider()


def get_ocr_provider() -> OCRProvider:
    return NullOCRProvider()


def _uses_local_retrieval() -> bool:
    # Anthropic has no embeddings endpoint; "anthropic" mode keeps local retrieval.
    return _provider_mode() in ("local", "anthropic")


def get_embedding_provider() -> EmbeddingProvider:
    if _uses_local_retrieval():
        return LocalHashingEmbeddingProvider()
    return NullEmbeddingProvider()


def get_search_provider() -> SearchProvider:
    if _uses_local_retrieval():
        return LocalSimilaritySearchProvider()
    return NullSearchProvider()
