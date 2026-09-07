# AI Agent & Intelligence Surface Plan

Companion to [product-gap-analysis.md](product-gap-analysis.md) §A/§D. Covers JusticeOS Today, the Next Best Action Engine, Matter Memory, and the supervised agent framework. Depends on [rag-production-plan.md](rag-production-plan.md) being substantially complete before agents do anything beyond `READ`/`SUGGEST` against real content.

## Design principle (non-negotiable)

Every agent capability defaults to `READ` + `SUGGEST`. Nothing in this plan may:
- File with a court, send a settlement offer, finalize a deadline, determine privilege, delete evidence, change permissions, transfer trust funds, submit a final bill, or send a sensitive draft externally — without an explicit human action, per master-prompt §34.
- Silently promote AI output to verified/authoritative status — the existing `AIApproval` pattern (immutable, human-only) is the template every new "confirm" action must follow, including `MatterMemory` verification and `DeadlineCandidate` approval.

## 1. NextBestActionEngine

**What it is**: a read-only aggregation service, not a new source of truth. It queries existing models (`CourtEvent`/`Deadline`/`CourtPreparationItem` from `apps.court_prep`, `AIOutput` from `apps.ai`, `Document`/`DocumentVersion` from `apps.documents`, `MatterAssignment` from `apps.matters`) per organization/member and produces a ranked list of recommendations.

**Shape of a recommendation** (per master-prompt §4): `priority`, `title`, `matter`, `reason`, `source`, `recommended_action`, `requires_review`. This can be a plain dataclass/serializer output — it does not need to be persisted as a new model, since it's always recomputed from live data (similar to how `CourtPreparation.readiness_percentage` is a computed `@property`, never stored).

**Authorization**: the engine must run recommendations through `apps.matters.policies.bulk_matter_access` (already exists and is the batched, N+1-safe version used by matter/document list views) — a recommendation about a matter the requesting user can't access must never be generated, not merely filtered client-side.

**Initial recommendation sources** (ship incrementally, in this order since each only needs data that already exists):
1. Court events within N days with `readiness_percentage < 100` (data already exists in `apps.court_prep`).
2. Unconfirmed `AI_SUGGESTED` deadlines awaiting approval (`Deadline.is_confirmed=False` — already exists).
3. `AIOutput` rows still `NEEDS_REVIEW`/`GENERATED` older than N days (already exists).
4. Documents uploaded but never opened/reviewed by an assignee (needs a lightweight "viewed" signal — could reuse `AuditEvent` if document views are already audited, otherwise needs a small addition).
5. Once P1 (RAG) ships: AI-detected potential deadlines from `DeadlineCandidate` (new, see [rag-production-plan.md](rag-production-plan.md)).
6. Once Billing 2.0 ships: suggested time entries pending approval.

**AttentionCenter** is simply the frontend surface for this engine's output — a `frontend/app/(app)/dashboard/attention-center.tsx` panel, following the same query-and-render pattern as `ai-panel.tsx`/`court-prep-panel.tsx`.

## 2. JusticeOS Today dashboard

Replace/extend the current static counts in `frontend/app/(app)/dashboard/page.tsx` (open matters, client count, recent matters) with the AttentionCenter output grouped by severity (CRITICAL/HIGH/NORMAL/BILLING per master-prompt §3.1). This is purely a frontend + read-model change; no new authorization surface.

## 3. Matter Command Center

Convert the current stacked-panel matter detail page (`frontend/app/(app)/matters/[matterId]/page.tsx` + `ai-panel.tsx`/`court-prep-panel.tsx`/`deadlines-panel.tsx`) into a tabbed layout: Overview, Timeline, Documents, Evidence, People, Tasks, Deadlines, Court Prep, Messages, Research, Billing, AI, Activity. Ship tabs as their backing data exists — Overview/Documents/Deadlines/Court Prep/AI can be built immediately from existing data; Timeline/Messages/Billing/Research require features from other plans first. Do not stub tabs with fake data — an empty state is correct, a fabricated one is not.

## 4. Matter Memory

**New model** (in `apps.ai` or a new small `apps.matter_memory` app — recommend the latter to keep `apps.ai` focused on execution/RAG, not knowledge-curation):

```
MatterMemoryItem
  matter (FK)
  source_type      # DOCUMENT | AI_OUTPUT | COMMUNICATION | MANUAL | ...
  source_id
  content_reference  # pointer, not a copy of privileged text — same discipline as SearchChunk
  verification_status  # SOURCE_FACT | ATTORNEY_VERIFIED | AI_SUGGESTED | AI_INTERPRETATION | UNVERIFIED
  created_by
  approved_by        # nullable; only set by an explicit human action
  created_at
  updated_at
```

**Authorization**: reuses `has_matter_access` exactly like every other matter-scoped resource — no new policy code.

**The critical rule**: `verification_status` starts at `AI_SUGGESTED`/`AI_INTERPRETATION`/`UNVERIFIED` for anything AI-derived and can **only** move to `ATTORNEY_VERIFIED` via an explicit endpoint requiring a specific permission (new `matter_memory.verify` code, following the existing `ai.approve`/`court_prep.manage` pattern), never automatically. Mirror `AIApproval`'s immutability: once verified, the verification record itself is never edited, only superseded by a new one if the underlying fact changes.

## 5. Supervised Agent Framework

**Agents** (per master-prompt §33): `MatterCoordinatorAgent`, `DocumentIntakeAgent`, `CourtPreparationAgent`, `ClientFollowUpAgent`, `BillingAssistantAgent`, `IntakeAgent`, `KnowledgeAgent`.

**Capability levels** (per agent, per action type): `READ`, `SUGGEST`, `DRAFT`, `CREATE_PENDING`, `EXECUTE_WITH_APPROVAL`. Default for every agent, every action: `READ` + `SUGGEST` only.

**Architecture**:
- Each agent is a service function (or small class) that reads matter-scoped context through existing selectors/policies — it never gets its own bypass query path.
- Every agent action that isn't pure `READ` creates a row in a new `AgentAction` audit model (`agent_type`, `action_type`, `capability_level_used`, `matter`, `payload_summary`, `status: PENDING_REVIEW | APPROVED | REJECTED | EXECUTED`, `created_at`, `decided_by`, `decided_at`) — this is deliberately parallel in spirit to `AIApproval`/`DeadlineApproval`, not a new authorization system.
- `CREATE_PENDING` actions (e.g. a drafted document request, a suggested time entry) create real rows in a `PENDING`-style status on the *actual* target model (e.g. `DocumentRequest.status=REQUESTED` pending confirmation, or a `SuggestedTimeEntry` row) rather than a separate "agent staging" table — this avoids building a second data model that has to stay in sync with the real one.
- `EXECUTE_WITH_APPROVAL` is reserved for actions where the agent proposes and a human clicks one confirm button (e.g. "send this client reminder now") — it must still log the same `AgentAction` record and must never be reachable without a preceding human-visible review step.

**Never build**: autonomous execution of anything on the master-prompt §34 prohibited list (court filings, final legal advice, evidence deletion, privilege determination, deadline finalization without `DeadlineApproval`, settlement offers, permission changes, trust-fund transfers, unreviewed final bills, external sends of sensitive drafts). These should be enforced at the capability-level configuration layer (an agent simply has no `EXECUTE_WITH_APPROVAL` capability registered for these action types at all — not merely "trusted not to use it").

## 6. Morning Brief

A scheduled (Celery Beat) daily read-model per user, built entirely from the NextBestActionEngine's output plus calendar/billing data once those exist. AI may summarize the assembled facts into prose, but the underlying facts themselves come from trusted system data — the brief's factual claims (court date, deadline count, document count) must never originate solely from an LLM call, only its phrasing may.

## Build order (respecting dependencies)

1. NextBestActionEngine (read-only, no new authorization surface, ships immediately) → AttentionCenter UI → JusticeOS Today dashboard.
2. Matter Memory (needs its own small approval permission but no RAG dependency — can ship in parallel with #1).
3. Matter Command Center tabs (incremental, gated by each tab's backing feature).
4. Supervised agents — **only after** [rag-production-plan.md](rag-production-plan.md)'s P1 items are done, since every non-trivial agent capability needs real document/search content to act on. Building agents against `NullSearchProvider`/`NullAIProvider` first would produce test coverage that doesn't transfer to real behavior.
5. Morning Brief last, since it's the thinnest layer once #1–#3 exist.
