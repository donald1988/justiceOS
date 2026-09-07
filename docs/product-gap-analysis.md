# Product Gap Analysis — Market-Leading Upgrade Audit

This is a read-only audit of the current JusticeOS codebase against the "Market-Leading Upgrade" target state. It does not change any code. See [market-upgrade-roadmap.md](market-upgrade-roadmap.md) for prioritization and [production-readiness.md](production-readiness.md), [rag-production-plan.md](rag-production-plan.md), [ai-agent-plan.md](ai-agent-plan.md), [client-experience-plan.md](client-experience-plan.md), [revenue-plan.md](revenue-plan.md), and [security-hardening-plan.md](security-hardening-plan.md) for the deep-dive plans this audit points to.

**Status legend**: `IMPLEMENTED` (production-shaped, tested) · `PARTIAL` (foundation/seam exists, real behavior missing) · `STUB` (interface/placeholder only, e.g. a `Null*` provider) · `MISSING` (nothing exists) · `BLOCKED` (needs an external decision/credential/vendor before work can start).

Baseline facts used throughout this audit: backend test suite is 66 tests (`backend/apps/*/tests/`, `backend/tests/`), CI runs `ruff`, `mypy`, `pip-audit`, `npm audit`, `hadolint`, `trivy config`, and a migration dry-run (`.github/workflows/ci.yml`). Frontend is Next.js App Router, hand-built components (no shadcn/ui), TanStack Query, no Playwright/axe tests written yet despite `@playwright/test` being an installed dependency (`frontend/package.json`).

## A. Intelligence Surface (JusticeOS Today / Next Best Action / Matter Command Center / Matter Memory)

| Capability | Status | Existing Files | Existing Tests | Security Impact | Market Importance | Complexity | Priority | Dependencies |
|---|---|---|---|---|---|---|---|---|
| Dashboard ("JusticeOS Today") | PARTIAL | `frontend/app/(app)/dashboard/page.tsx` (static open-matter/client counts + recent matters list only) | None dedicated | Low | Critical | Medium | P2 | Next Best Action Engine (below) |
| NextBestActionEngine | MISSING | none | none | Low (read-only aggregation) | Critical | High | P2 | Needs a read-model aggregating matters/deadlines/documents/AI outputs/court-prep per org — see [ai-agent-plan.md](ai-agent-plan.md) |
| AttentionCenter UI | MISSING | none | none | Low | Critical | Medium | P2 | Depends on NextBestActionEngine |
| Matter Command Center (tabbed matter page: Overview/Timeline/Documents/Evidence/People/Tasks/Deadlines/Court Prep/Messages/Research/Billing/AI/Activity) | PARTIAL | `frontend/app/(app)/matters/[matterId]/page.tsx` + `ai-panel.tsx`, `court-prep-panel.tsx`, `deadlines-panel.tsx` (stacked panels, not tabs; no Timeline/Evidence/People/Tasks/Messages/Research/Billing/Activity tabs) | `apps/matters/tests/*`, `apps/ai/tests/*`, `apps/court_prep/tests/*` | Low | High | Medium | P2 | Timeline/Entities/Messaging/Billing features below |
| MatterMemory (verified-knowledge layer with `SOURCE_FACT`/`ATTORNEY_VERIFIED`/`AI_SUGGESTED`/`AI_INTERPRETATION`/`UNVERIFIED`) | MISSING | none | none | **High** (must never let AI silently upgrade to verified) | High | High | P2 | Should reuse `apps.ai.models.AIApproval`'s "explicit approval only" pattern; needs new model in `apps.ai` or a new `apps.matter_memory` app |
| Daily Morning Brief (aggregation across court/deadlines/meetings/documents/billing/messages) | MISSING | none | none | Low | Medium | Medium | P3 | Depends on Calendar, Messaging, Billing 2.0 all existing first |

## B. Document Intelligence Pipeline

| Capability | Status | Existing Files | Existing Tests | Security Impact | Market Importance | Complexity | Priority | Dependencies |
|---|---|---|---|---|---|---|---|---|
| Secure upload + checksum + synchronous scan gate | IMPLEMENTED | `apps/documents/services.py` (`upload_document`), `apps/documents/models.py` (`DocumentVersion.ProcessingStatus`) | `apps/documents/tests/*` | — | — | — | — | — |
| Malware scanning (production) | STUB | `apps/documents/scanning.py` (`SignatureMalwareScanner` recognizes only the EICAR test string) | `apps/documents/tests/*` (EICAR-only) | **Critical** — must not be sold as "malware scanning" without a real engine | Critical | Medium | **P0** | Vendor decision (ClamAV daemon vs. cloud AV API) — see [production-readiness.md](production-readiness.md) |
| Document download/streaming | IMPLEMENTED | `apps/documents/views.py` (`DocumentDownloadView`), `apps/portal/views.py` (`PortalDocumentDownloadView`) | `apps/documents/tests/*`, `apps/portal/tests/*` (implicit via manual verification; no dedicated adversarial test yet for the download endpoint specifically) | Low | High | — | — | Add an explicit adversarial test asserting a `REJECTED` version 404s on download |
| Object storage (production) | STUB | `apps/documents/storage.py` (`LocalDocumentStorage` = `MEDIA_ROOT` filesystem only) | `apps/documents/tests/*` | Medium (no durability/replication in prod) | High | Low-Medium | **P0** | Azure Blob Storage adapter behind the existing `DocumentStorageProvider` protocol — no domain code changes needed |
| OCR | STUB | `apps/ai/providers.py` (`OCRProvider` protocol + `NullOCRProvider` returns `""`) | none | Low | High | High | P1 | Azure AI Document Intelligence account — see [rag-production-plan.md](rag-production-plan.md) |
| Text extraction (non-scanned files) | MISSING | none | none | Low | High | Medium | P1 | Needed even before OCR for text-native PDFs/DOCX |
| Chunking | MISSING | none (only `apps.ai.models.SearchChunk` metadata row exists, nothing populates it from real text) | `apps/ai/tests/*` (chunks are hand-created fixtures in tests, never pipeline-produced) | Medium (chunk classification must propagate correctly) | High | Medium | P1 | Depends on text extraction/OCR |
| Embeddings | STUB | `apps/ai/providers.py` (`EmbeddingProvider` + `NullEmbeddingProvider` returns `[[len(text)]]`) | none | Low | High | Medium | P1 | Vendor decision (Azure OpenAI embeddings vs. other) |
| Document classification (auto-detect category/type) | MISSING | `Document.category` is a manually-selected enum at upload time only (`apps/documents/models.py`) | n/a | Low | Medium | Medium | P2 | Depends on text extraction |
| Entity extraction (people/orgs/dates/money) | MISSING | none | none | Low | High | High | P2 | Depends on text extraction; feeds Matter Entities (below) |
| Date/deadline candidate extraction | MISSING | none (only manual `Deadline` creation exists in `apps/court_prep`) | n/a | **Medium** (must never auto-confirm a deadline) | High | Medium-High | P2 | Must land as a new `DeadlineCandidate` model requiring `DeadlineApproval` before becoming a real `Deadline`, reusing existing approval architecture |
| Document Intelligent Inbox (review/accept/edit suggested metadata) | MISSING | none | none | Low | High | Medium | P2 | Depends on classification + entity/date extraction |
| Document relationships (`REFERENCES`/`SUPERSEDES`/etc.) | MISSING | none | none | Low | Medium | Medium | P3 | Depends on entity extraction for auto-suggestion; can ship manual-only first |
| Matter timeline (`TimelineEvent`) | MISSING | none | none | Low | High | Medium | P2 | Can ship manual-entry timeline before AI-suggested events |
| Entity graph (`MatterEntity`/`EntityRelationship`) | MISSING | none | none | Low | Medium | High | P7 | Long-horizon; depends on entity extraction being reliable first |
| Contradiction detection | MISSING | none | none | **High** (must use neutral language, never "LIAR"/"FRAUD") | Medium | High | P7 | Depends on entity/timeline extraction maturity |

## C. RAG / Search / AI Core

| Capability | Status | Existing Files | Existing Tests | Security Impact | Market Importance | Complexity | Priority | Dependencies |
|---|---|---|---|---|---|---|---|---|
| AI execution/output/approval audit trail | IMPLEMENTED | `apps/ai/models.py` (`AIExecution`, `AIOutput`, `AIApproval`) | `apps/ai/tests/test_ai_security.py` | — | — | — | — | — |
| Authorization-gated retrieval (pre-filter + re-filter) | IMPLEMENTED — **this is a genuine differentiator, do not weaken it** | `apps/ai/services.py` (`ask_matter_question`, `authorized_chunks_for_matter`) | `apps/ai/tests/test_ai_security.py::test_compromised_search_provider_cannot_smuggle_unauthorized_chunks` | — | — | — | — | Must be preserved verbatim when a real search provider is wired in — see [rag-production-plan.md](rag-production-plan.md) §"RAG Index Security" |
| Production AI provider (generation) | STUB | `apps/ai/providers.py` (`NullAIProvider` returns a canned "[UNVERIFIED AI DRAFT]" string) | `apps/ai/tests/*` | **High** (prompt injection surface once wired) | Critical | Medium | P1 | Azure OpenAI (or chosen vendor) credentials — BLOCKED on procurement decision |
| Production embedding/search provider | STUB | `apps/ai/providers.py` (`NullEmbeddingProvider`, `NullSearchProvider`) | `apps/ai/tests/*` | Medium | Critical | High | P1 | Azure AI Search — BLOCKED on procurement decision |
| Citation model (page/paragraph/transcript/timestamp) | PARTIAL | `apps/ai/models.py` (`SourceCitation` currently only stores `search_chunk` + `excerpt_reference` string; no page/paragraph/timestamp fields) | `apps/ai/tests/*` | Low | High | Low-Medium | P1 | Needs a migration adding structured citation fields — see [rag-production-plan.md](rag-production-plan.md) |
| Citation click-through (open doc at exact location) | MISSING | none (frontend `ai-panel.tsx` renders citation count only, no click-through) | none | Low | High | Medium | P1 | Depends on citation model above + a document viewer with page/paragraph anchors |
| AI Orchestrator / ModelRouter / AIPolicyEngine | MISSING | `apps/ai/providers.py` has flat factory functions (`get_ai_provider()`), no routing logic | none | Medium | High | Medium | P1 | Should sit in front of `get_ai_provider()` without changing its call sites |
| Prompt-injection defenses | MISSING (beyond the existing authorization double-filter, which is a different threat class) | none | none | **High** | High | Medium | P1 | Needs explicit test suite once a real generation provider exists |
| Profession-aware AI context | MISSING | `apps.professionals` models exist (`ProfessionalType`, `PracticeArea`) but `apps.ai.services` never reads them | none | Low | Medium | Low | P2 | Wire `ProfessionalType`/`PracticeArea` into the prompt-construction step |
| Firm Knowledge (`FirmKnowledgeItem`) | MISSING | none | none | **High** (must never auto-index private matters firm-wide) | Medium | Medium | P6 | Needs an explicit "publish to firm knowledge" approval step, mirroring `AIApproval` |
| AI Trust Center (admin visibility into providers/models/usage/cost/retention) | MISSING | none | none | Low | Medium | Medium | P6 | Depends on AI usage tracking below |
| AI usage/cost tracking & budgets | PARTIAL | `apps/ai/models.py` (`AIExecution` already has token/cost fields per the doc) — **verify exact field names before building the dashboard** | `apps/ai/tests/*` | Low | Medium | Low-Medium | P6 | Aggregation/reporting layer only; storage already exists |

## D. Court Readiness, Deadlines & Case Prep

| Capability | Status | Existing Files | Existing Tests | Security Impact | Market Importance | Complexity | Priority | Dependencies |
|---|---|---|---|---|---|---|---|---|
| Court events + readiness checklist (live %) | IMPLEMENTED | `apps/court_prep/models.py`, `services.py`, `court-prep-panel.tsx` | `apps/court_prep/tests/test_court_prep_security.py` | — | — | — | — | — |
| Court Readiness 2.0 (documents/evidence/witnesses/tasks/deadlines/client-items breakdown) | PARTIAL (only a generic checklist-item percentage today, not the multi-category breakdown) | `apps/court_prep/models.py` (`CourtPreparationItem.ItemType`) | `apps/court_prep/tests/*` | Low | High | Medium | P2 | Mostly a serializer/UI grouping change over existing data — low risk to ship early |
| Deadline confirm/approval workflow | IMPLEMENTED | `apps/court_prep/services.py` (`create_deadline`, `approve_deadline`) | `apps/court_prep/tests/*` | — | — | — | — | — |
| Deadline reminder scheduling (data model) | IMPLEMENTED | `apps/court_prep/models.py` (`DeadlineReminder`), `services.py` (`_schedule_reminders`, `due_reminders`) | `apps/court_prep/tests/*` | — | — | — | — | Needs a dispatcher — see Celery Beat below |
| Deadline reminder **dispatch** (actually sending them) | IMPLEMENTED | `apps/court_prep/tasks.py::dispatch_due_reminders`, `apps/accounts/tasks.py::send_email_task` | `apps/court_prep/tests/test_reminder_dispatch.py` | Low | **High** (a scheduled feature that doesn't fire is worse than not advertising it) | Low | — | Scheduled via `CELERY_BEAT_SCHEDULE` every 5 minutes |
| `DeadlineCandidate` (AI-suggested from document pipeline) | MISSING | none | none | Medium | High | Medium | P2 | Depends on document date-extraction |
| Court Preparation Package export (PDF/DOCX) | MISSING | none | none | Low | Medium | Medium | P3 | Depends on Timeline + Entities being populated to be worth generating |
| Real `Court`/`CourtSystem` reference models | MISSING (`court`/`judge` are plain text fields on `Matter`) | `apps/matters/models.py` | n/a | Low | Low | Low | P8 | Deferred since 1D; still low urgency |
| Docket monitoring / court-integration provider | MISSING | none | none | Low | Medium | High | P7 | **BLOCKED** — requires a licensed court-data provider; do not scrape |

## E. Client Experience & Portal

| Capability | Status | Existing Files | Existing Tests | Security Impact | Market Importance | Complexity | Priority | Dependencies |
|---|---|---|---|---|---|---|---|---|
| Client portal (narrow serializers, dedicated policies) | IMPLEMENTED | `apps/portal/*` (no models — reads through existing `ClientPortalAccess`/`MatterParticipant`/`DocumentShare`) | `apps/portal/tests/*` | — | — | — | — | — |
| Portal document download | IMPLEMENTED | `apps/portal/views.py::PortalDocumentDownloadView` | manual verification (see gap above — add adversarial test) | Low | — | — | — | — |
| Portal invite → portal-shell redirect integration | PARTIAL (`/portal/accept` sends the user to `/login`, which correctly detects a membership-less user and forwards to `/portal`, but the two flows aren't otherwise wired together) | `frontend/app/portal/accept/page.tsx`, `frontend/app/login/page.tsx` | none | Low | Low | Low | P3 | Cosmetic only |
| Secure messaging (lawyer↔client, internal) | MISSING | none | none | **High** (attachments, read receipts, must never leak privileged body content into email/SMS previews) | High | High | P3 | New app; needs its own policy layer mirroring `apps.portal.policies` |
| Document requests (`DocumentRequest`/`DocumentRequestItem`) | MISSING | none | none | Medium | High | Medium | P3 | Natural extension of existing `DocumentShare`/portal upload gap (portal currently has no upload endpoint at all — internal-only today) |
| Client portal document **upload** | MISSING (portal is read-only today; only internal users can upload via `DocumentUploadView`) | `apps/documents/views.py` (no portal equivalent) | none | Medium | High | Medium | P3 | Needed before Document Requests can be end-to-end |
| Appointment booking | MISSING | none | none | Low | Medium | Medium | P3 | Depends on Calendar |
| Invoice viewing / payments (client-facing) | MISSING | none | none | **High** (must be a completely separate ledger from JusticeOS subscription billing) | High | High | P5 | Depends on Billing 2.0 — see [revenue-plan.md](revenue-plan.md) §"Two Payment Systems" |
| White-label portal (logo/brand colors/custom domain) | MISSING | none | none | Low (must not compromise a11y/security via custom CSS) | Medium | Medium | P3 | Enterprise-tier gated via Entitlements |
| E-signature packets | MISSING | none | none | Medium | Medium | Medium | P4 | Vendor abstraction (DocuSign/Adobe Sign) — do not build custom crypto signing |
| Calendar (unified court/deadlines/meetings/tasks) | MISSING | none | none | Low | High | Medium | P3 | Outlook/Google two-way sync is a later integration, not a blocker for a first internal calendar view |

## F. Growth: Intake / CRM / Conflict Checking

| Capability | Status | Existing Files | Existing Tests | Security Impact | Market Importance | Complexity | Priority | Dependencies |
|---|---|---|---|---|---|---|---|---|
| Lead / intake / consultation / engagement pipeline | MISSING | none | none | Medium (leads will contain PII pre-engagement) | High | High | P4 | New app; must be tenant-scoped like everything else (`TenantQuerySet`) |
| Profession-aware intake templates | MISSING | none (`ProfessionalType`/`PracticeArea` exist and could drive this) | none | Low | Medium | Medium | P4 | Depends on Lead/Intake models existing first |
| Conflict checking | MISSING | none | none | **High** (must never auto-certify "no conflict") | High | Medium-High | P4 | Searches existing `Client`/`MatterParticipant`/entity data — needs entity extraction to be most useful, but a basic name-search version can ship without it |
| Lead automation workflow | MISSING | none | none | Medium (must not auto-reject prospects via AI inference alone) | Medium | Medium | P4 | Depends on Lead pipeline + Celery Beat for reminders |

## G. Revenue: Billing, Time Tracking, Stripe

| Capability | Status | Existing Files | Existing Tests | Security Impact | Market Importance | Complexity | Priority | Dependencies |
|---|---|---|---|---|---|---|---|---|
| Subscription plans + org subscription (SaaS billing foundation) | IMPLEMENTED (foundation) | `apps/billing/models.py`, `services.py`, `views.py` | `apps/billing/tests/test_billing_security.py` | — | — | — | — | — |
| Seat-limit enforcement | IMPLEMENTED | `apps/billing/services.py::enforce_seat_limit` (counts active members + pending invitations) | `apps/billing/tests/*` | — | — | — | — | Matter-count limit (`matter_limit`) is defined on the model but **not yet enforced anywhere** — MISSING |
| Stripe (real payment processor) | STUB (`NullPaymentProvider`) | `apps/billing/providers.py` | `apps/billing/tests/*` (test the seam, not Stripe) | **High** (webhook signature verification, idempotency, no raw card data) | Critical | Medium-High | P5 | Stripe account + webhook secret — BLOCKED on procurement |
| Entitlements/usage service (feature flags per plan) | MISSING | none (`SubscriptionPlan.seat_limit`/`matter_limit` are the only two gates today, checked ad hoc) | n/a | Low | High | Medium | P5 | Should replace scattered `if plan.seat_limit` checks with a single `EntitlementService` |
| Billing rates / time entries / expenses / invoices (law-firm-side, distinct from JusticeOS SaaS billing) | MISSING | none | none | **High** (must be a completely separate model/ledger from `apps.billing`'s SaaS subscription — see master prompt §40) | High | High | P5 | New app, e.g. `apps.practice_billing`, to avoid ever conflating the two payment systems |
| Suggested time capture | MISSING | none | none | Medium (must never auto-bill) | High | Medium-High | P5 | Depends on activity signals (document views, AI queries, etc.) already partially available via `AuditEvent`/`AIExecution` |
| Financial/analytics reporting | MISSING | none | none | Low | Medium | Medium | P6 | Depends on Billing 2.0 |

## H. Firm Intelligence, Security & Trust

| Capability | Status | Existing Files | Existing Tests | Security Impact | Market Importance | Complexity | Priority | Dependencies |
|---|---|---|---|---|---|---|---|---|
| Audit event log (immutable, tenant-scoped) | IMPLEMENTED | `apps/audit/models.py`, `services.py` | `apps/audit/tests/*` (via other apps' security tests) | — | — | — | — | — |
| Transactional outbox (creation side) | IMPLEMENTED | `apps/common/models.py::OutboxEvent`, `services.py::record_outbox_event` | `apps/organizations/tests/test_events.py` | — | — | — | — | — |
| Outbox **dispatcher** (actually publishing pending events) | IMPLEMENTED | `apps/common/tasks.py::dispatch_pending_outbox_events`, `apps/common/events.py` (`LoggingEventPublisher` — a real broker adapter is a future drop-in behind the same `EventPublisher` protocol) | `apps/common/tests/test_outbox_dispatch.py` | Medium (dead-letter after 5 retries; still no real external broker) | High | Medium | — | Scheduled via `CELERY_BEAT_SCHEDULE` every 60 seconds |
| Security Center (admin visibility: MFA adoption, sessions, failed logins, shares, downloads, permission changes) | MISSING | Underlying data mostly exists (`UserSession`, `LoginAttempt`/suspicious-login audit events per Phase 1B, `DocumentShare`, `UserPermission`) but there is no aggregated admin view | none | Low (read-only aggregation) | High | Medium | P6 | Pure read-model over existing tables — low risk |
| Security Score (configuration completeness only) | MISSING | none | none | **Medium** — must be labeled as configuration completeness, never breach-risk probability, per master prompt §48 | Medium | Low | P6 | Depends on Security Center |
| `/trust` and `/security` public pages | MISSING | none | none | **Medium** — must not claim SOC 2/ISO/HIPAA/FedRAMP unless independently validated | Medium | Low | P6/marketing | Content-only; no backend dependency |
| Analytics (matters/clients/workload/billing/AI usage) | MISSING | none | none | Low (must avoid surfacing privileged matter substance to admins) | Medium | Medium | P6 | Depends on Billing 2.0 + AI usage tracking |
| Value dashboard ("time saved", documents classified, etc.) | MISSING | none | none | Low (any "time saved" figure must be labeled an estimate) | Low-Medium | Low | P6 | Cosmetic once other counters exist |
| Integrations framework (M365/Outlook/Google/OneDrive/SharePoint/Drive/Dropbox/Box/DocuSign/Stripe) | MISSING | none | none | Medium (OAuth token storage, scoped access) | Medium-High | High | P6 | Should be an adapter framework, not per-integration domain coupling |
| Migration Center (import from Clio/MyCase/Filevine/CSV/cloud drives) | MISSING | none | none | Medium (must never silently overwrite; dry-run/preview required) | Medium-High | High | P6 | New app: `MigrationJob`/`MigrationMapping`/`MigrationIssue`/`MigrationAudit` |

## I. Production Readiness & Platform

See [production-readiness.md](production-readiness.md) for the full checklist; summarized here for completeness of the gap table.

| Capability | Status | Existing Files | Existing Tests | Security Impact | Market Importance | Complexity | Priority | Dependencies |
|---|---|---|---|---|---|---|---|---|
| Structured JSON logging + request/correlation IDs | IMPLEMENTED | `config/logging.py`, `config/middleware.py` | implicit (used across all tests) | — | — | — | — | — |
| OpenTelemetry / metrics (API latency, DB latency, Celery queue depth, AI latency/cost, search latency) | MISSING | none | none | Low | High (needed before real scale) | Medium | P0/P1 | Needs an OTel exporter + a metrics backend decision |
| Celery worker process | PARTIAL → mostly DONE (`dispatch_pending_outbox_events`, `dispatch_due_reminders`, `send_email_task` now exist and are scheduled) | `apps/common/tasks.py`, `apps/court_prep/tasks.py`, `apps/accounts/tasks.py`, `config/celery.py` | `apps/common/tests/test_outbox_dispatch.py`, `apps/court_prep/tests/test_reminder_dispatch.py`, `apps/accounts/tests/test_email_tasks.py` | Low | High | Low-Medium | — | A `celery worker`/`celery beat` process still needs adding to `docker-compose.yml` |
| Celery Beat schedule | IMPLEMENTED | `config/settings/base.py::CELERY_BEAT_SCHEDULE` | (covered by the task tests above) | Low | High | Low | — | — |
| Production email provider | PARTIAL (async/retry wrapper done; vendor not yet selected) | `apps/accounts/tasks.py::send_email_task`, `apps/accounts/services.py` (`transaction.on_commit` for the atomic call site) | `apps/accounts/tests/test_email_tasks.py` | Low | High | Low-Medium | **P0** | Vendor decision (Azure Communication Services / SendGrid / SES / Postmark) — only an `EMAIL_BACKEND` config change once chosen |
| Notifications (in-app/SMS/push abstraction) | MISSING | none | none | Medium (must never put privileged content in SMS/email previews) | Medium | Medium | P3 | Depends on production email first |
| Production object storage | STUB (see Document Intelligence Pipeline above) | `apps/documents/storage.py` | `apps/documents/tests/*` | Medium | High | Low-Medium | **P0** | Azure Blob Storage credentials |
| Production malware scanning | STUB (see Document Intelligence Pipeline above) | `apps/documents/scanning.py` | `apps/documents/tests/*` | **Critical** | Critical | Medium | **P0** | Vendor decision |
| Secrets management (vault vs. `.env`) | PARTIAL (local `.env` + `python-dotenv`; `docs/deployment.md`/`docs/security.md` reference Azure Key Vault as the production target but nothing in code integrates with it yet) | `backend/config/settings/base.py` | n/a | **High** for production | High | Medium | P0 | Azure Key Vault wiring at deploy time, not application code |
| Container security scanning | IMPLEMENTED (Phase 1G) | `.github/workflows/ci.yml` (`hadolint`, `trivy config`) | CI-verified | — | — | — | — | Only static Dockerfile scans; no scan of an actual built image yet (Docker isn't installed on this dev machine) |
| Dependency scanning | IMPLEMENTED (Phase 1G) | `.github/workflows/ci.yml` (`pip-audit`, `npm audit`) | CI-verified | — | — | — | — | — |
| SAST | MISSING (ruff/bandit-style `S` rules run via ruff's `S` ruleset already catch some issues, but no dedicated SAST tool) | `backend/pyproject.toml` (`ruff` `S` rules) | CI-verified (partial) | Medium | Medium | Low | P0 | Could add `bandit` or a CodeQL workflow |
| DAST | MISSING | none | none | Medium | Medium | Medium | P0 | Needs a staging environment to run against |
| External penetration test | MISSING (explicitly deferred in every phase to date) | n/a | n/a | **High** | High | n/a (external) | P0 | **BLOCKED** — requires budget/vendor selection |
| Backup/restore | IMPLEMENTED (Phase 1G, ORM-level `dumpdata`/`loaddata`; binary `mysqldump` path exists but unexercised — no Docker/mysql CLI on this dev machine) | `Makefile` (`db-backup`, `db-restore`, `db-backup-compose`, `db-restore-compose`) | manually verified, not automated | Medium | High | Low | P0 | A disaster-recovery **drill** (not just a backup) is still missing |
| Playwright browser test suite | STUB (dependency installed, zero test files) | `frontend/package.json` (`@playwright/test`) | none | Low | High (regression safety net) | Medium | P0 | See [production-readiness.md](production-readiness.md) for the priority flow list |
| Accessibility beyond lint | PARTIAL (`eslint-config-next`'s bundled `jsx-a11y` rules only; no axe-core, keyboard-nav tests, or manual screen-reader pass) | `frontend/eslint.config.mjs` | `npm run lint` (CI-verified) | Low | High | Medium | P0 | Needs `axe-core` + Playwright wiring |
| Mobile responsiveness | PARTIAL (existing CSS has breakpoints for the dashboard/sidebar down to 540px; no dedicated mobile-first pass on Court/Deadlines/AI panels) | `frontend/app/globals.css` (`@media` rules) | none | Low | High | Medium | P2 | — |
| Public landing page upgrade (outcome-focused copy, full section set) | PARTIAL (Phase 8 added a features section + pricing teaser; missing Product Demo, JusticeOS Today, Court Readiness, Evidence-backed AI, Security, Professional Workflows, Integrations, ROI, Testimonials, FAQ sections) | `frontend/app/page.tsx` | `npm run build` (CI-verified) | Low | High | Low-Medium | P2/marketing | — |
| Demo matter / synthetic sandbox | PARTIAL (`seed_demo_data` management command exists but is a real seed script the operator runs, not a self-service in-app "try a demo" sandbox) | `backend/apps/common/management/commands/seed_demo_data.py` | manually verified | Low (must never use real customer data — current script only uses synthetic data, which is correct) | Medium | Low | P2 | Could be exposed as a one-click "load demo data" onboarding step |
| Onboarding flow (register→type→practice area→jurisdiction→first client→first matter→upload→AI question) | PARTIAL (current wizard covers account type/professional type/practice areas/workspace entry; does not walk the user through creating a first client/matter/document/AI question in one guided flow) | `frontend/app/onboarding/page.tsx` | manually verified | Low | High | Medium | P2 | — |

---

**Note on "existing tests" accuracy**: test file paths above were verified via direct file reads and greps in this session. Where a row says "manual verification" or "none dedicated", that reflects the actual state as of 2026-09-07 — it is not a hedge.
