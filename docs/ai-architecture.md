# AI Architecture

## Status

Phase 5 foundation implemented: `apps.ai` provides the `AIExecution`/`AIOutput`/`AIApproval`/`SourceCitation` models and the provider-protocol interfaces below, each backed by a deterministic no-network adapter. No real AI provider, orchestrator, or model router is wired in yet — see [implementation-plan.md](implementation-plan.md) for validated/deferred detail.

## Principle

AI assists; the attorney decides. AI output is never automatically an official case fact, an approved deadline, or a granted permission. Every AI feature is auditable, attributable to a specific execution, and subject to human review before it affects a matter's authoritative record.

## Provider Abstraction

All AI capabilities are accessed through protocol interfaces so no provider is hardcoded into domain code:

```python
class AIProvider(Protocol):
    async def generate(self, request): ...

class OCRProvider(Protocol):
    async def extract(self, document): ...

class EmbeddingProvider(Protocol):
    async def embed(self, texts): ...

class SearchProvider(Protocol):
    async def search(self, query, context): ...
```

Azure OpenAI is the preferred production provider, but the architecture must permit alternatives without rewriting domain code — providers are configuration-selected adapters, matching the existing dependency-inversion convention in [architecture.md](architecture.md).

## Model Router

An `AI Orchestrator` selects models by workload tier rather than using one model everywhere, and model identifiers are configuration-driven (never hardcoded string literals scattered through views/services):

- **Low cost / high volume:** classification, metadata extraction, entity extraction, task extraction.
- **Medium:** summaries, document comparison, client-communication drafts.
- **Advanced:** matter reasoning, court preparation, complex evidence analysis.

## Execution Record (`AIExecution`)

Every AI call is persisted for audit, cost tracking, and model evaluation:

```text
AIExecution
  id, organization_id, user_id, professional_type_id, matter_id, jurisdiction_id
  task_type, provider, model, prompt_version
  status, token_usage, estimated_cost
  started_at, completed_at
```

## Output and Approval

```text
AIOutput
AIApproval
SourceCitation
```

`AIOutput.status` is one of `GENERATED`, `NEEDS_REVIEW`, `APPROVED`, `REJECTED`, `SUPERSEDED`. Content in `GENERATED`/`NEEDS_REVIEW` is never surfaced as an authoritative case fact, deadline, or client-visible statement until an authorized professional records an `AIApproval`.

## Profession-Aware Context

`professional_type`, `practice_area`, `matter_type`, `jurisdiction`, and `ProfessionalPreference` (see [professional-profile.md](professional-profile.md)) may be supplied as prompt context to improve terminology, emphasis, and recommended workflow (for example a criminal defense court-preparation prompt emphasizing discovery/evidence/witnesses vs. an immigration prompt emphasizing forms/filing dates). This context personalizes phrasing and prioritization only; it never authorizes retrieval of content the user could not otherwise access, and it never causes the system to present unverified legal advice as confirmed fact.

## Retrieval Dependency

AI features that answer questions about matter content depend on the RAG pipeline in [rag-architecture.md](rag-architecture.md) for grounded, citable answers. AI generation without a traceable source is not used for case-fact assertions.
