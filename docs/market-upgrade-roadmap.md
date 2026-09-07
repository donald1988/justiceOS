# Market Upgrade Roadmap

Prioritized implementation order derived from [product-gap-analysis.md](product-gap-analysis.md). Follows the master prompt's P0–P9 structure, but re-ranked against what actually exists today rather than assumed from scratch. **No code has been changed as part of producing this roadmap.**

## Guiding rule (unchanged architecture)

Every item below must be built by **extending** these existing seams, never by creating a parallel system:
- `apps.matters.policies.has_matter_access` — the single matter-authorization gate.
- `apps.documents.policies` / `apps.portal.policies` — document and portal visibility.
- `apps.ai.services.authorized_chunks_for_matter` + the pre-filter/re-filter double-check — RAG authorization.
- `apps.audit.services.record_audit_event` / `apps.common.services.record_outbox_event` — every mutation's audit/event trail.
- `Null*` provider pattern (`apps.ai.providers`, `apps.documents.storage`/`scanning`, `apps.billing.providers`) — every external integration gets a Protocol + deterministic no-network adapter first.
- `TenantQuerySet` — every new tenant-owned model.

Any change to these seams requires an ADR per master-prompt §73 before implementation.

## P0 — Close Production Gaps

Nothing here requires new domain features; it makes existing claims true and closes real security/reliability gaps.

1. **Celery Beat + first real tasks — DONE.** `apps/common/tasks.py::dispatch_pending_outbox_events` and `apps/court_prep/tasks.py::dispatch_due_reminders` are implemented, tested, and scheduled via `CELERY_BEAT_SCHEDULE` in `config/settings/base.py` (every 60s / 5min respectively). A daily digest hook is not yet needed since Morning Brief hasn't started.
2. **Production email — PARTIALLY DONE.** `apps/accounts/tasks.py::send_email_task` makes delivery async/retried (Celery `@shared_task` with `max_retries=5`), and `apps/accounts/services.py` enqueues it (`transaction.on_commit(...)` inside the atomic `register_user`, direct `.delay()` in `create_password_reset`). **Still open**: selecting and configuring a real vendor (SendGrid/ACS/SES/Postmark) via `EMAIL_BACKEND` — the code seam is ready, only the vendor account/credentials are missing.
3. **Production object storage adapter.** Implement an Azure Blob Storage (or S3-compatible) adapter for `apps.documents.storage.DocumentStorageProvider` — zero domain code changes required, this is purely swapping `get_storage_provider()`'s return value behind a settings flag.
4. **Production malware scanner adapter.** Same pattern for `apps.documents.scanning.MalwareScanner` — this one is a **release blocker**, not a nice-to-have; the product cannot truthfully claim malware protection today.
5. **Secrets management.** Wire Azure Key Vault (or chosen vault) into deployment configuration; `config/settings/production.py` should read from the vault, not raw env vars, for anything sensitive.
6. **Observability baseline.** Structured logging already exists; add OpenTelemetry instrumentation for request latency, DB query latency, and Celery task duration/failure — this is what makes every other P0/P1 item debuggable in production.
7. **Playwright + accessibility test suite.** `@playwright/test` is already a dependency with zero tests. Priority flows (per master-prompt §61): register → login → onboarding → create client → create matter → upload document → ask AI → approve AI output → create court event → approve AI deadline → client portal → download document → upgrade subscription → tenant isolation. Add `axe-core` scans on the same flows.
8. **SAST in CI.** Ruff's `S` (bandit-style) ruleset already runs; add a dedicated SAST pass (e.g. CodeQL) for defense in depth.
9. **Disaster-recovery drill.** Backup/restore already works (Phase 1G); actually rehearse a full restore-from-scratch drill and document the runbook.
10. **External penetration test.** BLOCKED on vendor/budget selection — schedule this once P0 items 1–6 are done, not before (no point pen-testing a storage/email/malware stack that's known to be a stub).

**Do not start P1 signature-feature work (agents, Matter Memory, etc.) before items 1–4 above are done** — building intelligence on top of a storage/email/malware stack that's still a `Null*` stub means re-testing everything twice.

## P1 — Complete the Intelligence Foundation

Sequenced because each stage depends on the previous one populating real data:

1. Text extraction (non-scanned PDFs/DOCX) — cheapest win, no OCR vendor needed yet.
2. OCR provider adapter (Azure AI Document Intelligence) for scanned documents, behind the existing `OCRProvider` protocol.
3. Chunking service that actually populates `apps.ai.models.SearchChunk` from extracted text (today `SearchChunk` rows only exist as hand-built test fixtures).
4. Embedding provider adapter + Azure AI Search (or chosen vector store) behind the existing `EmbeddingProvider`/`SearchProvider` protocols.
5. Production AI generation provider behind `AIProvider`, **only after** prompt-injection test coverage exists (write the adversarial tests against `NullAIProvider` first, since the authorization-scope tests already prove the double-filter pattern works independent of which provider is plugged in).
6. Citation model upgrade (`SourceCitation` gains page/paragraph/section/timestamp fields) + frontend click-through to open the source document at that location. This is explicitly called out as a trust differentiator — ship it as its own increment, not bundled into the search work.
7. AI Orchestrator / ModelRouter as a thin layer in front of `get_ai_provider()` — do not let it leak model names into `apps.ai.services` or views.

**Security note**: at every step, the existing pre-filter (`authorized_chunks_for_matter`) → provider call → re-filter pattern in `apps.ai.services.ask_matter_question` must remain exactly as strict. The malicious-provider test (`test_compromised_search_provider_cannot_smuggle_unauthorized_chunks`) must keep passing unmodified as real providers replace the Null ones.

## P2 — Signature Features

Now that P0/P1 give real document content and real AI output to work with:

1. **NextBestActionEngine + AttentionCenter + JusticeOS Today dashboard.** This is a read-only aggregation over data that mostly already exists (court events, deadlines, AI outputs, documents, matter assignments) — build it as a selector/read-model, not new source-of-truth tables.
2. **Matter Command Center tabs.** Convert the current stacked-panel matter page into the tabbed Overview/Timeline/Documents/Evidence/People/Tasks/Deadlines/Court Prep/Messages/Research/Billing/AI/Activity surface. Ship tabs incrementally as their backing features land (Timeline/Messages/Billing tabs depend on features below).
3. **MatterMemory.** New model with `source_type`/`source_id`/`verification_status`/`created_by`/`approved_by`, mirroring the existing `AIApproval` "explicit human action only" pattern — AI must never self-promote to `ATTORNEY_VERIFIED`.
4. **Matter Timeline (manual entry first, AI-suggested events once P1's extraction pipeline exists).**
5. **Document Intelligent Inbox** for reviewing AI-suggested matter/type/dates/entities before they're accepted.
6. **`DeadlineCandidate`** flowing into the existing `DeadlineApproval` workflow — no new approval mechanism, reuse the one that exists.
7. **Court Readiness 2.0** (documents/evidence/witnesses/tasks/deadlines/client-items breakdown) — mostly a UI/serializer grouping change over `CourtPreparationItem.ItemType`, low risk.

## P3 — Client Experience

1. Client portal document **upload** (currently portal is read-only) — prerequisite for everything else in this tier.
2. Document Requests (`DocumentRequest`/`DocumentRequestItem`) with portal-visible status.
3. Secure messaging (lawyer↔client, internal), with its own narrow serializers mirroring `apps.portal`'s pattern — never reuse internal-only serializers for portal-visible messages.
4. Calendar (internal-only unified view first; Outlook/Google two-way sync is a later integration).
5. White-label portal branding (Enterprise-gated via Entitlements).

## P4 — Growth (CRM / Intake / Conflict Checking)

New tenant-scoped app for `Lead`/`IntakeForm`/`IntakeSession`/`Consultation`/`ConflictCheck`/`Engagement`. Conflict checking must never auto-certify "no conflict" — always attorney-review-required output, same posture as the contradiction-detection feature in P7.

## P5 — Revenue

1. Practice-side billing (`BillingRate`/`TimeEntry`/`Expense`/`Invoice`) as a **separate app and ledger** from `apps.billing` (JusticeOS's own SaaS subscription billing) — master prompt §40 is explicit that these must never be mixed. Naming suggestion: `apps.practice_billing`.
2. Suggested time capture (derived from `AuditEvent`/`AIExecution` activity signals that already exist) — never auto-bills, always requires explicit approval.
3. Stripe adapter replacing `NullPaymentProvider` for JusticeOS's own subscriptions specifically (not law-firm/client payments — see P3/P5 split above).
4. EntitlementService/UsageService replacing the current ad hoc `plan.seat_limit` checks.

## P6 — Firm Intelligence

Security Center, Security Score (configuration-completeness framing only), AI Trust Center, Firm Knowledge (explicit-approval-only indexing), analytics, integrations framework, Migration Center.

## P7 — Advanced Intelligence

Entity graph, evidence graph, contradiction detection (neutral-language only), supervised agent framework with `READ`/`SUGGEST`/`DRAFT`/`CREATE_PENDING`/`EXECUTE_WITH_APPROVAL` capability levels (default `READ`+`SUGGEST`), docket monitoring (BLOCKED on a licensed data provider — no scraping).

## P8 — Scale / P9 — International

Out of scope until P0–P7 are substantially complete; no current architecture blocks them later (modular monolith + legal-pack pattern per `docs/architecture.md` ADR-001/ADR-004 already anticipates this).

## Recommended First Sprint — IMPLEMENTED

Items 1 and 2 below are done (backend suite 73 tests, up from 66; `ruff`/`mypy config tests`/`manage.py check`/migration dry-run all clean). Item 3's vendor selection remains open.

1. ~~Outbox dispatcher Celery task + Celery Beat schedule~~ — done (`apps/common/tasks.py`, `apps/common/events.py`).
2. ~~Deadline reminder dispatcher Celery task~~ — done (`apps/court_prep/tasks.py`).
3. Production email adapter (SendGrid/ACS/SES — whichever is fastest to procure) — the async/retry wrapper (`apps/accounts/tasks.py::send_email_task`) is done; only the vendor account/credentials remain, wired purely via the `EMAIL_BACKEND` setting with no further code changes.
