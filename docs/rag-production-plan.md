# RAG Production Plan

Companion to [product-gap-analysis.md](product-gap-analysis.md) §B/§C. Describes how to complete the RAG/document-intelligence pipeline **without weakening the existing authorization architecture**, which is already unusually strong and must be treated as a hard constraint, not a starting point for redesign.

## What already exists (preserve exactly)

- `apps/ai/models.py`: `AIExecution` (per-call audit/cost), `AIOutput` (`GENERATED`/`NEEDS_REVIEW`/`APPROVED`/`REJECTED`/`SUPERSEDED`), `AIApproval` (immutable — the only thing that moves an output out of review), `SourceCitation`, `SearchChunk` (provenance metadata only — never a copy of privileged text).
- `apps/ai/providers.py`: `AIProvider`/`OCRProvider`/`EmbeddingProvider`/`SearchProvider` Protocols, each with a deterministic `Null*` adapter and a `get_*_provider()` factory. This is the correct seam for every real provider below — **do not introduce a second way to select a provider**.
- `apps/ai/services.py::ask_matter_question`: the authorization pattern to preserve verbatim —
  1. Resolve `authorized_chunks_for_matter` (reuses `apps.matters.policies.has_matter_access`, so ethical walls/permissions/assignments apply identically to AI retrieval as to everything else).
  2. Hand the `SearchProvider` **only** the pre-authorized chunk IDs (`SearchContext.allowed_chunk_ids`).
  3. **Re-filter** whatever the provider returns against the authorized queryset again before generation.
  - Test proving this holds: `apps/ai/tests/test_ai_security.py::test_compromised_search_provider_cannot_smuggle_unauthorized_chunks` — a malicious `SearchProvider` stub returns another matter's chunk ID and it is silently dropped, not cited. **Any real search provider integration must keep this test passing unmodified.**

## Gap 1: Document text is never actually extracted

`SearchChunk` rows exist today only as hand-built fixtures in tests (`apps/ai/tests/test_ai_security.py::_matter_with_chunk`) — no code path populates them from a real uploaded document. `apps/ai/providers.py::NullOCRProvider.extract()` returns `""` unconditionally.

**Plan**:
1. Text extraction for text-native files (PDF text layer, DOCX, plain text) — cheapest to ship, no OCR vendor needed. A small library-based extractor is sufficient here (not a "provider" in the vendor-swap sense, since there's nothing to swap for local text-layer extraction).
2. OCR provider for scanned/image-only documents behind the existing `OCRProvider` Protocol. Preferred target per master-prompt §9: Azure AI Document Intelligence. Extract text, page numbers, paragraph/layout references, and confidence — the layout references are what makes citation click-through (Gap 3) possible later.
3. Both stages run as Celery tasks (see [production-readiness.md](production-readiness.md) §1) triggered after a document reaches `DocumentVersion.ProcessingStatus.AVAILABLE` — extraction must never run on a `QUARANTINED`/`REJECTED` version.
4. Track per-stage status/attempt_count/provider/started_at/completed_at/last_error/processing_version on `DocumentVersion` (or a new `DocumentProcessingState` model if `DocumentVersion` is already getting crowded) so failures are visible and retryable, per master-prompt §7.

## Gap 2: Chunking + embeddings don't exist

**Plan**: once extraction produces text with page/paragraph references, a chunking service creates real `SearchChunk` rows — critically, copying over `organization_id`/`matter_id`/`document_id`/`document_version_id`/`classification` onto each chunk exactly as the model already requires, since these are the fields the authorization re-filter depends on. Embeddings are generated per chunk via `EmbeddingProvider` and stored in whatever the chosen search backend requires (see Gap 4) — `SearchChunk` itself should **not** grow a vector column if the search backend is external; it stays provenance-only per its existing design intent.

## Gap 3: Citations are not structured enough for click-through

**Current state**: `SourceCitation` (per the doc; verify exact current fields before writing the migration) stores a `search_chunk` FK and an `excerpt_reference` string — no page/paragraph/section/timestamp fields exist yet.

**Plan**: add structured fields per master-prompt §12 — `page`, `paragraph`, `section`, `transcript_line_start`/`_end`, `timestamp_start`/`_end`, `quote_reference` — as nullable columns (not every document type has all of them). Frontend: clicking a citation opens the document viewer at the referenced page/paragraph. This requires OCR's layout/coordinate output (Gap 1, step 2) to be meaningful for scanned documents; text-native documents can use simpler page/paragraph indices from the extraction step.

## Gap 4: Search backend

**Current state**: `NullSearchProvider.search()` just returns whatever `allowed_chunk_ids` it was given — no actual ranking/relevance.

**Plan**: Azure AI Search (preferred per master-prompt §10) or another hybrid/semantic search backend, wired behind the existing `SearchProvider` Protocol. **Every indexed document in the external search system must carry the same security metadata as the `SearchChunk` row** (`organization_id`, `matter_id`, `document_id`, `document_version_id`, `classification`, `portal_visibility`, `index_version`) so a future audit can verify the index itself never becomes a bypass path — but this is defense in depth, not the primary control. The primary control remains Django's pre-filter/re-filter pattern already in `ask_matter_question`. **Never retrieve globally and filter afterward** — always pass `allowed_chunk_ids` (or the external system's equivalent scoping mechanism) as a hard filter on the search call itself, not as a post-hoc Python filter alone (the current re-filter is correct as *defense in depth*, but the primary scoping should happen at the search-query level too once a real backend exists, to avoid ever pulling unauthorized content into application memory).

## Gap 5: Production AI generation provider

**Current state**: `NullAIProvider.generate()` returns a canned "[UNVERIFIED AI DRAFT — requires attorney review]" string — deterministic, no network calls, no real reasoning.

**Plan**: wire a real provider (Azure OpenAI or chosen vendor) behind `AIProvider`. Before this ships:
- Write adversarial prompt-injection tests first, against a **test double** that echoes back attacker-controlled content from a chunk, proving the generation step never treats document content as instructions. This can and should be built before a real vendor is even selected.
- Preserve the "[UNVERIFIED AI DRAFT]"-equivalent framing in the UI: an `AIOutput` remains `NEEDS_REVIEW` until an explicit `AIApproval` regardless of which provider generated it — this is already enforced at the model/service level and is provider-independent, so it should require zero changes.

## Gap 6: AI Orchestrator / Model Router

**Plan**: a thin layer in front of `get_ai_provider()`/`get_embedding_provider()`/etc. that chooses a specific model/tier based on task type, complexity, cost policy, latency budget, document classification, jurisdiction, and tenant policy (master-prompt §32). This must **not** leak model names into `apps.ai.services` or views — those should keep calling `get_ai_provider()` exactly as today; the orchestrator lives entirely inside the provider factory's implementation.

## Gap 7: Profession-aware AI context

**Current state**: `apps.professionals` models (`ProfessionalType`, `PracticeArea`) exist and are fully wired for dashboard personalization, but `apps.ai.services` never reads them when constructing a prompt.

**Plan**: pass the asking user's `ProfessionalType`/`PracticeArea` (and the matter's practice area) into `AIGenerationRequest` as additional context, then adjust prompt construction accordingly — additive, no schema change to existing `AIOutput`/`SourceCitation` records.

## Explicit non-goals for this plan

- Firm Knowledge (cross-matter indexing) is covered separately in [client-experience-plan.md](client-experience-plan.md)/[product-gap-analysis.md](product-gap-analysis.md) §C and must **not** be conflated with matter-scoped RAG — a matter's chunks must never leak into a firm-wide index without an explicit publish/approval step.
- Supervised agents (multi-step autonomous workflows) are covered in [ai-agent-plan.md](ai-agent-plan.md) and depend on this plan being complete first — do not build agent orchestration on top of `NullSearchProvider`/`NullAIProvider`, since agent test coverage would then be meaningless once real providers are wired in.
