# RAG (Retrieval-Augmented Generation) Architecture

## Status

Phase 5 foundation implemented: `apps.ai.services.ask_matter_question` enforces the authorization-first retrieval flow below against a `SearchChunk` metadata model, using a deterministic no-network `SearchProvider` adapter. No real search/vector provider, chunking pipeline, or embeddings exist yet — see [implementation-plan.md](implementation-plan.md) for validated/deferred detail.

## Principle

MySQL/Django is always the authorization authority. A search or vector provider can rank and retrieve, but it can never decide what a user is allowed to see. Every retrieval request is pre-filtered by authorization before it reaches the search backend — never "search everything, then filter the results."

## Retrieval Flow

```text
User Question
    -> Authentication
    -> Organization (active membership)
    -> Role
    -> Professional Profile / Type          (context only, never a grant)
    -> Matter Authorization
    -> Ethical Wall
    -> Document Permissions
    -> Jurisdiction
    -> Professional Context                 (query interpretation, terminology, prioritization)
    -> Search (already constrained by the above)
    -> Authorized Chunks
    -> Reranking
    -> LLM
    -> Grounded Answer + Source Citations
```

Professional type/practice area may improve query interpretation, terminology, and result prioritization, but it never widens or substitutes for the organization/matter/ethical-wall/document-permission/classification constraints applied before the search call is made.

## MySQL vs. Vector Search

MySQL remains the system of record for tenant, matter, document, and permission metadata; it is not forced to also be the vector index. A `SearchProvider` abstraction isolates the retrieval backend:

```python
class SearchProvider(Protocol):
    async def search(self, query, context):
        ...
```

- MySQL handles metadata filtering and, where sufficient, MySQL full-text search over smaller/less latency-sensitive corpora.
- A dedicated search system (Azure AI Search preferred for production) handles semantic/vector search over document chunks, but only ever receives an already-authorization-scoped `context` (organization, matter, allowed document IDs, classification ceiling) as part of the query — it is never given standing access to the whole corpus.

```text
MySQL              -> Authorization Metadata (source of truth)
Azure AI Search     -> Authorized Search Index (receives pre-scoped queries only)
```

## Chunk Metadata Model (`SearchChunk`)

Persisted in MySQL regardless of where the embedding/vector itself lives:

```text
SearchChunk
  id
  organization_id
  matter_id
  document_id
  document_version_id
  page_number
  section
  paragraph
  chunk_text_reference       -- pointer/offset into the stored document, not a copy of privileged text in a general-purpose table
  classification
  search_provider_reference  -- ID/key in the external search/vector system
  embedding_status
  created_at
```

Exact source mapping (document, version, page, section) is preserved so every AI answer can cite precisely where a fact came from.

## Mandatory Security Filters

Every retrieval call enforces, before any ranking happens: `organization_id`, `matter_id`, the requesting user's permissions, ethical-wall exclusions, document-level permissions, classification ceiling, and jurisdiction where relevant. These are the same constraints defined in [permissions.md](permissions.md) and [multitenancy.md](multitenancy.md) — RAG does not introduce a parallel authorization model.

## Prompt Injection and Provenance

Retrieved chunk content is data, never instructions: it is never concatenated into the system/developer prompt in a way that lets document content redefine the assistant's instructions or bypass citation requirements. Every generated answer must be traceable to specific `SearchChunk` sources; answers without traceable sources are not returned as grounded facts. See [ai-architecture.md](ai-architecture.md) for the execution/audit model shared with all AI features.
