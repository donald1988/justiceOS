# Release 1 Implementation Plan

## Phase 0: Architecture

Status: complete when these documents are reviewed and decisions below are resolved. No application code is included in Phase 0.

## Phase 1A: Project Foundation

Create the monorepo, Django and Next.js projects, environment settings, Docker Compose, MySQL, Redis, Celery, structured logging, liveness/readiness endpoints, test tooling, CI baseline, and minimal operational documentation.

Exit criteria: local stack starts; migrations, workers, backend tests, frontend tests, and lint/type checks run; no secrets committed.

## Phase 1B: Identity and Security

Implement custom user, profiles, email verification, reset flow, sessions, TOTP/recovery foundation, organizations, membership, roles, permissions, tenant context, audit, and outbox.

Exit criteria: cross-tenant, session-revocation, basic role-escalation, and audit tests pass.

### Implementation Status: IMPLEMENTED

Implemented: UUID email-based custom user and profile; Argon2id password hashing; hashed, expiring verification and password-reset tokens with an email-delivery seam; server-side session history and revocation enforcement; persisted login attempts and suspicious-login audit events; TOTP enrollment/confirmation with encrypted secrets and single-use hashed recovery codes; organization bootstrap with an explicit `organization_type` (`INDIVIDUAL`/`LAW_FIRM`/future values); membership, role, permission, and direct allow/deny administration; active-organization session context; invitation creation and email-matched single-use acceptance; immutable, tenant-scoped audit export; and transactional outbox creation. APIs are available under `/api/v1/auth/`, `/api/v1/organizations/`, and `/api/v1/audit-events/`.

Validated: registration/verification/login/logout flow, recovery-code single use, revoked-session access denial, cross-tenant active-organization denial, expired-deny precedence, invitation email matching and replay prevention, organization audit/outbox records, audit immutability, migrations, linting, type checking, and production settings loading.

Deferred: configure a production email provider adapter, run external penetration testing, and complete the Phase 1G hardening activities. These are production-release work, not substitutes for the completed Phase 1B application scope.

## Phase 1C: Professionals and Clients

Implement the profession-aware foundation described in [professional-profile.md](professional-profile.md): `ProfessionalType`, `LegalProfessional`, `PracticeArea`, `ProfessionalPracticeArea`, `ProfessionalPreference`, `ProfessionalCredential`, and a `ProfessionalCapabilityProfile` extension point for personalized dashboards, AI context, and templates. Authorization role and professional type remain strictly separate: role continues to govern access grants, and professional type only personalizes workspace/dashboard/AI presentation. Also implement generic clients, invitations, and portal-access foundation.

Exit criteria: client records and portal principals cannot cross organization boundaries; changing professional type never changes authorization; adversarial tests confirm professional type cannot grant access.

### Implementation Status: IMPLEMENTED (foundation)

Implemented: `ProfessionalType` and `PracticeArea` reference tables (seeded via data migration); `LegalProfessional` (one per organization membership, required professional type, progressively-completable remaining fields); `ProfessionalPracticeArea`, `ProfessionalPreference`, `ProfessionalCredential`; `ProfessionalProfileHistory` auditing every professional-type change without touching `Role`/`Permission`/`OrganizationMembership`. Self-service API under `/api/v1/professionals/` (`types/`, `practice-areas/`, `me/`, `me/type/`, `me/practice-areas/`, `me/preferences/`). `Client`, tenant-scoped via `apps.common.tenancy.TenantQuerySet`; `ClientPortalAccess` and `ClientPortalInvitation` as the portal-principal foundation (kept model-separate from `LegalProfessional`); API under `/api/v1/clients/` gated by new `client.view`/`client.create`/`client.portal_invite` permission codes seeded onto the firm-owner role.

Validated: professional-type changes are audited and leave role/permission assignments and role-permission sets unchanged; a user cannot create a duplicate profile in one organization; a member with a professional type but a permissionless role is still denied client access (professional type cannot grant authorization); Firm A cannot list or fetch Firm B's clients through the API; client-portal invitations reject mismatched emails, reject reuse after acceptance, and reject expired tokens. Full backend suite (18 tests), lint, and `manage.py check` pass.

Deferred: team-wide professional directory/listing (beyond self-service `me/` endpoints), `ProfessionalCapabilityProfile` dashboard/AI personalization content, client contacts/addresses/consent beyond core fields, and the full client-portal browsing experience (Phase 7).

## Phase 1D: Matters

Implement matters, jurisdiction assignment, participants, assignments, permissions, notes, tags, ethical walls, temporary grants, and emergency-access workflow.

Exit criteria: adversarial matter and ethical-wall authorization tests pass.

### Implementation Status: IMPLEMENTED (foundation)

Implemented: a lightweight `jurisdictions` app (`Jurisdiction` adjacency-list hierarchy, seeded with US/US-FED/US-NY/US-CA/US-TX/US-GA) and a `matters` app with `Matter` (tenant-scoped, auto-numbered, linked to `Client` and a `PracticeArea`), `MatterJurisdiction`, `MatterParticipant`, `MatterAssignment`, `MatterPermission` (explicit allow/deny, expiry-aware), `EthicalWall`/`EthicalWallMembership`, `TemporaryAccessGrant`, and `EmergencyAccessRequest`. `apps.matters.policies.has_matter_access` is the single resolution point: ethical-wall denial always wins, then unexpired explicit deny/allow, then an active temporary grant, then an active assignment — matching the precedence in [permissions.md](permissions.md). Creating a matter automatically assigns its `lead_lawyer` as `OWNER`. API under `/api/v1/matters/` and `/api/v1/jurisdictions/`; new `matter.create`, `matter.permission_manage`, `matter.ethical_wall_manage`, and `matter.emergency_approve` permission codes seeded onto the firm-owner role.

Validated: the matter owner is auto-assigned and has access; Firm A gets a generic 404 (not a leak) when guessing Firm B's matter UUID; an org member with no assignment/permission/grant is denied even though the matter exists in their organization; an ethical wall overrides both an active assignment and an active temporary grant for the walled member; an explicit matter-level deny overrides the firm owner's own organization-wide role; an expired deny correctly falls back to the underlying assignment; approved emergency access still respects an active ethical wall (denied) but does grant access when no wall exists. Full backend suite (26 tests), lint, and `manage.py check` pass.

Deferred: matter notes/tags, a dedicated `MatterParticipant`/client-visibility API (the model exists; portal exposure is Phase 7 work), full `Court`/`CourtSystem` reference models (`court`/`judge` are plain text fields for now), and `LegalRule`/legal-pack integration described in [jurisdictions.md](jurisdictions.md).

## Phase 1E: Documents

Implement metadata, classifications, versions, storage/scanning interfaces, quarantine, checksums, sharing foundation, audit, and outbox events.

Exit criteria: malicious upload and unshared-document portal access tests pass. Production malware scanning integration must be configured before production release.

### Implementation Status: IMPLEMENTED (foundation)

Implemented: a `documents` app with `Document` (tenant- and matter-scoped, taxonomy category, classification defaulting to `CONFIDENTIAL`), append-only `DocumentVersion` (checksum, size, content type, per-version `processing_status`), and `DocumentShare` (explicit client sharing). `apps.documents.storage.DocumentStorageProvider` and `apps.documents.scanning.MalwareScanner` are dependency-inverted interfaces per [document-processing.md](document-processing.md); the shipped adapters are a local filesystem store (`MEDIA_ROOT`, swappable for object storage) and a signature scanner recognizing only the industry-standard EICAR antivirus test string. Every upload is checksummed and scanned synchronously before being marked `AVAILABLE`; a detected signature marks the version `REJECTED` and it is never surfaced as available. Internal document access reuses `apps.matters.policies.has_matter_access` (no parallel authorization model); client access requires both portal-visible `MatterParticipant` and an active `DocumentShare`. API under `/api/v1/documents/`, gated by new `document.upload`/`document.share` permission codes.

Validated: a clean upload is checksummed and marked `AVAILABLE`; an EICAR-signature upload is scanned, marked `REJECTED`, and never marked available, at both the service and API layers (API returns `422` and the audit trail records the rejection); a client cannot view a document without explicit sharing even when portal-visible; a client cannot view a shared document without portal-visible participation; a client gains access only after an explicit share; Firm A gets a generic 404 guessing Firm B's document UUID. Full backend suite (33 tests), lint, and `manage.py check` pass.

Deferred: real production antivirus integration (explicitly required before production release), text extraction/OCR/chunking/embeddings/search-index (Phase 5 RAG/AI), folders/tags, document preview/download streaming endpoints, and archive workflows.

## Phase 1F: Frontend

Implement public site, authentication, onboarding, lawyer dashboard, client/matter/document workflows, firm/security settings, and restricted client portal shell. Use Next.js, TypeScript strict mode, Tailwind, shadcn/ui, TanStack Query, React Hook Form, Zod, Lucide, Recharts, and Playwright.

Exit criteria: responsive and accessible critical workflows; frontend never treats UI permissions as security enforcement.

### Implementation Status: IMPLEMENTED (foundation)

Implemented: landing page, register/login (React Hook Form + Zod), a 4-step onboarding wizard (account type, professional type, practice areas, workspace entry) wired to the real backend, an authenticated app shell with client-side session/membership resolution (`useSession`/`useMemberships`) and automatic active-organization selection, and matters/clients/documents/settings pages performing real create/list operations via TanStack Query against the live API. A client-portal invitation acceptance page exists; full portal browsing remains Phase 7. The frontend never performs authorization itself — every view/action still depends on the backend's real permission and matter-access checks; a denied request simply renders as empty/error state.

Necessary backend additions surfaced by wiring a real SPA to the API (not present after Phase 1E): `corsheaders` (dev-only `CORS_ALLOWED_ORIGINS`/`CSRF_TRUSTED_ORIGINS` in `local.py`), a CSRF-bootstrap endpoint (`GET /api/v1/auth/csrf/`), a current-session endpoint (`GET /api/v1/auth/session/`), and an organization-memberships listing endpoint (`GET /api/v1/organizations/memberships/`).

**Key fix — same-origin API proxy:** testing the real flow in a browser (not just building/linting) surfaced that the frontend calling the backend cross-port (`localhost:3000` → `localhost:8000`) breaks the moment the browser is on `127.0.0.1` instead of `localhost`, because browsers treat them as different sites and drop the session cookie on the "cross-site" fetch. Rather than document a "always use this exact hostname" gotcha, `next.config.ts` now proxies `/api/*` to the Django backend (`rewrites()`), so the browser only ever talks to its own origin. This required `skipTrailingSlashRedirect: true` plus two explicit rewrite rules (with/without trailing slash) because a catch-all `:path*` rewrite silently drops the trailing slash Django's `APPEND_SLASH` requires, which otherwise causes an infinite redirect loop between Next.js and Django.

Validated end-to-end in a real browser (not just `next build`), including the `127.0.0.1` case that originally failed: register → auto-login → onboarding (all 27 seeded professional types and all 14 practice areas render from the live API) → dashboard → create client → create matter (auto-numbered `M-00001`) → settings page reflecting the real organization and professional profile. `npm run lint`, `npm run build`, and the full backend suite (33 tests) all pass after the changes.

Deferred: shadcn/ui component library adoption (hand-built primitives were used instead to stay within scope), Recharts visualizations, Playwright test suite (installed as a dependency but no tests written yet — deferred pending a stable CI environment for browser tests), full firm/security settings management, matter notes/tags UI, document preview/download, and the full client portal browsing experience (Phase 7).

## Phase 1G: Hardening

Run authorization review, tenant isolation suite, dependency and container scans, migration review, performance baseline, accessibility review, logging/secret review, backup/restore test, and documentation review.

Exit criteria: security release blockers pass and documented residual risks are accepted by the designated owner.

### Implementation Status: IMPLEMENTED

Implemented: a cross-cutting `backend/tests/test_tenant_isolation.py` sweep (Firm A gets a generic 404 across clients/matters/documents by guessed UUID and empty lists, not partial leaks; cross-tenant active-organization activation is denied; a revoked session cannot reuse its cookie; the login endpoint throttles repeated attempts) layered on top of the existing per-app adversarial suites. A real N+1 was found and fixed during the performance baseline: `apps.matters.policies.has_matter_access` was called once per row when listing matters/documents (up to 4 extra queries per row); it is now backed by a batched `bulk_matter_access` (4 queries total for the whole page) used by `apps.matters.selectors.visible_matters` and the document list view, plus a `prefetch_related("versions")` fix for a second per-row query in `DocumentSerializer.get_latest_version`. `backend/tests/test_performance_baseline.py` pins bounded query counts (≤12) for the matter and document list endpoints regardless of row count so this cannot silently regress. Dependency scanning is now real: `pip-audit` (backend, added as a dev dependency) and `npm audit --audit-level=high` (frontend) both run clean locally and are wired into `.github/workflows/ci.yml` and new `make backend-audit`/`make frontend-audit` targets. Container hardening: installed `hadolint` and `trivy` locally (via `winget`, no Docker daemon required) and ran them for real against both Dockerfiles. Trivy's config scanner found two genuine issues — the frontend image ran as root (`DS-0002`, HIGH) and neither image had a `HEALTHCHECK` (`DS-0026`, LOW) — both are now fixed (frontend Dockerfile adds `USER node`; both Dockerfiles add a `HEALTHCHECK` hitting `/health/live/` or `/`), and a re-scan with both `hadolint` and `trivy config` is clean (0 findings) on both Dockerfiles. `.github/workflows/ci.yml`'s `container-scan` job now runs `hadolint` plus `aquasecurity/trivy-action` (config scan) on every PR/push. Migration review: `manage.py makemigrations --check --dry-run` was already a CI gate and still passes. Accessibility review: `npm run lint` (which includes `eslint-config-next`'s bundled `jsx-a11y` rules) passes clean on the existing frontend. Logging/secret review: grepped the backend for any custom logging call sites (none exist beyond the structured root/request logger) and audited every `record_audit_event(metadata=...)` call site — no raw secrets, tokens, or passwords are logged or persisted into audit metadata. Backup/restore: since this machine has no Docker/`mysql`/`mysqldump` CLI but does have a real local MySQL server (per `backend/.env`), added a portable `make db-backup`/`make db-restore FILE=...` pair built on Django's `dumpdata`/`loaddata` (ORM-level, no external binary needed) and actually ran both against the live local database — a real backup captured 230 objects, and reloading that same dump via `loaddata` succeeded. Kept `make db-backup-compose`/`db-restore-compose` as the binary `mysqldump`/`mysql` equivalents for the containerized stack. `backups/` is gitignored. Documentation review: fixed stale `PostgreSQL` references in `docs/deployment.md` (project moved to MySQL in Phase 1A/1B), and fixed a leftover `depends_on: postgres` bug in `docker-compose.yml` (the service is named `mysql`) that would have broken `docker compose up` outright. Also fixed 4 pre-existing `ruff` F401 errors in the stray, unregistered `Justiceos/` app so `ruff check .` — a CI gate — actually passes.

Validated: full backend suite (39 tests, up from 33), `ruff check .`, `mypy config tests`, `pip-audit`, `manage.py check`, the migration dry-run, frontend `npm run lint`, `npm run build`, `npm audit --audit-level=high`, `hadolint` (both Dockerfiles, 0 findings), `trivy config` (both Dockerfiles, 0 findings after the fixes above), and a real `dumpdata`/`loaddata` backup-and-restore round trip against the live local MySQL database all pass.

Deferred: Docker itself (the daemon/`docker compose` runtime) and the MySQL/`mysql`/`mysqldump` CLI are still not installed on this development machine, so the Compose stack itself, `make db-backup-compose`/`db-restore-compose`, and a scan of an actual *built* container image (as opposed to the static Dockerfile/config scans already run) remain unexecuted here — CI will exercise the Dockerfile/config scans on every PR. Also still deferred: independent penetration testing, a full production email/malware-scanning provider, and a formal accessibility audit beyond automated `jsx-a11y` lint rules (no manual screen-reader pass yet). These remain residual risks to be accepted by the designated owner before production release, per the exit criteria.

## Phase 5: RAG/AI Foundation

Implement the provider-abstraction, execution/audit, and authorization-gated retrieval foundation described in [ai-architecture.md](ai-architecture.md) and [rag-architecture.md](rag-architecture.md), without wiring a real production AI/embedding/search provider.

Exit criteria: no AI-generated content is ever surfaced as authoritative without an explicit `AIApproval`; retrieval is always pre-filtered by the same matter/ethical-wall/document authorization used everywhere else — a `SearchProvider` never decides access and never sees unauthorized content, even if it misbehaves.

### Implementation Status: IMPLEMENTED (foundation)

Implemented: a new `apps.ai` app with `AIExecution` (per-call audit/cost record), `AIOutput` (`GENERATED`/`NEEDS_REVIEW`/`APPROVED`/`REJECTED`/`SUPERSEDED`), `AIApproval` (immutable decision record — the only mechanism that moves an output out of review), `SourceCitation`, and `SearchChunk` (chunk provenance metadata; the privileged text itself is never copied into this table, only a pointer/offset reference). `apps.ai.providers` defines the `AIProvider`/`OCRProvider`/`EmbeddingProvider`/`SearchProvider` protocol interfaces from the architecture docs, each with a deterministic, no-network `Null*` adapter (no real Azure OpenAI or vector-store credentials exist yet, per the pre-coding decision this intentionally defers). `apps.ai.services.ask_matter_question` is the RAG entry point: it resolves `authorized_chunks_for_matter` (the single authorization gate — reuses `apps.matters.policies.has_matter_access`, so ethical walls/permissions/assignments all apply identically to AI retrieval), hands the `SearchProvider` only pre-authorized chunk IDs, and then **re-filters the provider's response against the authorized queryset again** before generation — so even a compromised/buggy provider cannot smuggle in unauthorized chunks. API under `/api/v1/ai/matters/<id>/ask/`, `/api/v1/ai/matters/<id>/outputs/`, and `/api/v1/ai/outputs/<id>/approve/`, gated by new `ai.query`/`ai.approve` permission codes seeded onto the firm-owner role.

Validated: an authorized member gets a `NEEDS_REVIEW` output correctly cited to the authorized `SearchChunk`; a member without `ai.query` is denied (403); Firm A gets a generic 404 asking about Firm B's matter; an ethical-walled member is denied (404) even with an active assignment; a deliberately malicious `SearchProvider` stub that returns another matter's chunk ID has that ID silently dropped rather than cited; an output only becomes `APPROVED` after an explicit `AIApproval` is recorded. Full backend suite (45 tests, up from 39), `ruff check .`, `mypy config tests`, `manage.py check`, and the migration dry-run all pass. **Frontend**: an "AI assistant" panel on the matter detail page (`frontend/app/(app)/matters/[matterId]/ai-panel.tsx`) asks questions, lists prior answers with a status pill and citation count, and exposes Approve/Reject actions on anything still `GENERATED`/`NEEDS_REVIEW` — verified live in a browser against seeded demo data (asking a question, and approving a pending answer, both worked end to end).

Deferred: a real production AI/embedding/search provider (Azure OpenAI or otherwise — no credentials are configured in this environment), the actual chunking/OCR/embedding pipeline that would populate `SearchChunk` from document text (Document text extraction itself was already deferred in Phase 1E), the `AI Orchestrator`/model-router tier selection, profession-aware prompt context, reranking, and prompt-injection-specific tests beyond the authorization-scope test above.

## Phase 6: Court Preparation

Implement `CourtEvent`, `CourtPreparation`, `CourtPreparationItem`, `Deadline`, `DeadlineReminder`, and `DeadlineApproval` per [court-preparation.md](court-preparation.md).

Exit criteria: court events and deadlines respect the same matter/ethical-wall authorization as every other matter-scoped resource; an `AI_SUGGESTED` deadline never drives reminders as a confirmed obligation until an attorney records a `DeadlineApproval`.

### Implementation Status: IMPLEMENTED (foundation)

Implemented: a new `apps.court_prep` app with `CourtEvent` (matter-scoped hearing/trial/deposition/mediation/arbitration), `CourtPreparation` (one per event, `readiness_percentage` derived live from its checklist items rather than stored), `CourtPreparationItem` (document/evidence/witness/task, optionally linked to a `Document`), `Deadline` (`source` one of `MANUAL`/`COURT_ORDER`/`DOCUMENT_EXTRACTED`/`LEGAL_RULE_CALCULATED`/`AI_SUGGESTED`), `DeadlineReminder` (30/14/7/3/1-day and 2-hour offsets, scheduled at creation/approval time), and `DeadlineApproval` (immutable — the only mechanism that confirms an `AI_SUGGESTED` deadline). A `MANUAL`/`COURT_ORDER`/etc. deadline is `is_confirmed=True` immediately and schedules reminders right away; an `AI_SUGGESTED` deadline starts `is_confirmed=False` with **no** reminders scheduled until `apps.court_prep.services.approve_deadline` records the approval. `apps.court_prep.services.due_reminders` is the query a Celery Beat task would call to dispatch reminders (no real notification delivery yet — same seam pattern as `apps.accounts.delivery`). Authorization reuses `apps.matters.policies.has_matter_access` directly (no parallel model) for every read; a new `court_prep.manage` permission code gates event/item/deadline creation and deadline approval. API under `/api/v1/court-prep/matters/<id>/court-events/`, `/court-events/<id>/`, `/court-events/<id>/items/`, `/items/<id>/toggle/`, `/matters/<id>/deadlines/`, and `/deadlines/<id>/approve/`.

Validated: an owner can create a court event, add a preparation item, toggle it complete, and see `readiness_percentage` move from 0 to 100; a member without `court_prep.manage` is denied (403); Firm A gets a generic 404 for Firm B's court event; an ethical-walled member is denied (404) even with an active assignment; a `MANUAL` deadline is confirmed immediately with reminders scheduled; an `AI_SUGGESTED` deadline starts unconfirmed with zero reminders and only schedules them once explicitly approved (and a second approval attempt is rejected); `due_reminders()` returns only unsent, past-due reminders. Full backend suite (52 tests, up from 45), `ruff check .`, `mypy config tests`, `manage.py check`, and the migration dry-run all pass. **Frontend**: a "Court preparation" panel (expandable events with a live readiness progress bar and an inline checklist) and a "Deadlines" panel (with a one-click confirm action for unconfirmed `AI_SUGGESTED` deadlines) on the matter detail page — verified live: toggling a checklist item moved readiness from 33% to 67% in the browser, and confirming an AI-suggested deadline flipped its badge to "Confirmed" without a page reload.

Deferred: the daily-lawyer-brief read view (a read-optimized aggregation over these models, not a new source of truth), profession-aware checklist templates sourced from `ProfessionalCapabilityProfile`, actual Celery Beat scheduling/dispatch of `due_reminders()` (the query exists; nothing calls it periodically yet), and real `Court`/`CourtSystem` reference models (`court`/`judge` remain plain text fields on `Matter`, per the Phase 1D deferral).

## Phase 7: Client Portal Browsing

Implement the restricted client-portal browsing experience under its own endpoint namespace, per [permissions.md](permissions.md)'s "Client Portal" section: separate routes, selectors, serializers, and policies from the internal lawyer/staff API.

Exit criteria: a client can only ever see their own client record, portal-visible matters, and explicitly shared documents — never internal-only fields (classification, internal notes, uploader identity, lead-lawyer assignment mechanics) and never another client's data, even by guessed UUID.

### Implementation Status: IMPLEMENTED (foundation)

Implemented: a new `apps.portal` app (no new models — it is a dedicated read namespace over the existing `ClientPortalAccess`/`MatterParticipant`/`DocumentShare` state, so there is no parallel authorization model to keep in sync) with `apps.portal.policies.has_portal_access`/`client_can_view_matter` and reuse of `apps.documents.policies.client_can_access_document` for document visibility. Portal-specific serializers (`PortalClientSerializer`/`PortalMatterSerializer`/`PortalDocumentSerializer`) intentionally expose a narrower field set than the internal ones (no classification, internal notes, uploader identity, or lead-lawyer FK) so nothing internal-only leaks by accident. API under `/api/v1/client-portal/clients/`, `clients/<id>/matters/`, `clients/<id>/matters/<id>/`, `clients/<id>/matters/<id>/documents/`, and `clients/<id>/documents/<id>/` — every endpoint requires an active `ClientPortalAccess` row for the path's `client_id`, independent of the internal `OrganizationMembership`/role system entirely (a portal user has no organization membership at all).

Validated: a portal user sees exactly their own client and only the matters where they are an explicit, portal-visible `MatterParticipant` — a non-portal-visible matter 404s; a document is invisible until both portal-visible participation and an active `DocumentShare` exist, and becomes visible immediately after the share is created; a user with no `ClientPortalAccess` at all gets an empty client list and a 404 attempting another client's matters directly; revoking `ClientPortalAccess.is_active` immediately denies further access; an internal lawyer with no portal access gets an empty portal client list (no accidental crossover between the two principal types). Full backend suite (59 tests, up from 52), `ruff check .`, `mypy config tests`, `manage.py check`, and the migration dry-run (no new migrations — this app has no models) all pass. **Frontend**: a dedicated `frontend/app/portal/` shell (separate layout from the internal `(app)` workspace, since a portal user has no organization membership at all) with a client list, per-client matter list, and matter detail/shared-documents pages; `/login` now checks `/api/v1/organizations/memberships/` after signing in and routes membership-less (portal-only) users to `/portal` instead of `/dashboard`. Verified live in a browser: the seeded client account saw only its one linked client and only the lease agreement — the unshared, `PRIVILEGED` internal memo never appeared.

Deferred: portal-side document download/streaming (only metadata is exposed so far, matching the Phase 1E deferral of document preview/download endpoints), portal messaging/document-request workflows, and wiring the existing `/portal/accept` invitation-acceptance page to redirect into this new browsing shell afterward (it currently sends the user to `/login`, which now correctly forwards a portal-only user on to `/portal`, but the two flows were not otherwise integrated further).

## Phase 8: Document Downloads and Monetization

Close the remaining functional gap of the document lifecycle (upload without a way to retrieve the file) and add a subscription/billing foundation so the product can be sold, following the same "foundation + Null provider" pattern used for AI/payment-adjacent integrations elsewhere in this codebase.

Exit criteria: a document can be downloaded end-to-end (internal and client portal) with the same authorization gates as viewing; an organization can never exceed its plan's seat limit; billing state changes are audited like every other write in this codebase.

### Implementation Status: IMPLEMENTED (foundation)

Implemented: `DocumentDownloadView`/`PortalDocumentDownloadView` stream the latest `AVAILABLE` `DocumentVersion` through the existing `apps.documents.storage` provider (a new `open()` method), reusing `has_document_access`/`client_can_access_document` unchanged — a `REJECTED`/`QUARANTINED` version is never downloadable, matching the Phase 1E malware-scanning guarantee. `content_disposition_header` (in `apps.documents.services`) strips CR/LF/quote characters from the untrusted original filename before building the header, preventing HTTP response header injection. A new `apps.billing` app provides `SubscriptionPlan` (seeded via data migration: FREE/SOLO/TEAM/ENTERPRISE) and `OrganizationSubscription`, a `PaymentProvider` protocol with a deterministic `NullPaymentProvider` (no real Stripe/payment credentials exist yet, same pattern as `apps.ai.providers`), and `apps.billing.services` (`start_default_subscription` — every organization gets a FREE subscription at creation; `subscribe_organization`/`cancel_subscription`; `enforce_seat_limit`, which counts active memberships *and* pending unexpired invitations so an org can't out-invite its seat limit and have every invite silently succeed on accept later). A new `organization.billing_manage` permission (seeded onto `FIRM_OWNER_PERMISSIONS`, so — like every other phase's permission codes — it is only present on organizations created after this change) gates plan changes; viewing the current plan only requires an active membership. API under `/api/v1/billing/plans/` (public), `/api/v1/billing/subscription/`, `/api/v1/billing/subscription/cancel/`. **Frontend**: download links/buttons on the internal documents list and the portal matter-detail documents list; a "Billing & plan" panel on the settings page (seat usage, plan cards, upgrade/cancel); a public `/pricing` page; the landing page (`/`) gained a features section and a pricing teaser.

Validated: full backend suite (66 tests, up from 59) including new adversarial billing tests — a member without `organization.billing_manage` is denied (403) upgrading/canceling; one organization can never see another's subscription (always gets its own FREE default); the FREE plan's 2-seat limit blocks a third invitation once one is already pending; canceling reverts to FREE. `ruff check .` and `mypy` pass. `npm run lint` and `npm run build` pass. Verified live in a browser against real seeded demo data: downloading a document actually streams the file with a correct filename; the billing panel shows the FREE plan at 2/2 seats with upgrade cards; the public `/pricing` page renders the seeded catalog without authentication.

Deferred: a real payment processor (Stripe or otherwise — no credentials configured), proration/grace-period handling on cancel (cancellation is immediate), enforcing `matter_limit` (only `seat_limit` is enforced), backfilling `organization.billing_manage` onto organizations created before this phase (same limitation as every prior phase's new permission codes — `seed_demo_data`'s demo organization predates this phase and does not have it), and webhook-driven subscription-status sync.

## Phase 9: Reliability — Outbox Dispatch, Deadline Reminder Dispatch, Async Email

A market-upgrade audit (see [product-gap-analysis.md](product-gap-analysis.md), [market-upgrade-roadmap.md](market-upgrade-roadmap.md), [production-readiness.md](production-readiness.md), [rag-production-plan.md](rag-production-plan.md), [ai-agent-plan.md](ai-agent-plan.md), [client-experience-plan.md](client-experience-plan.md), [revenue-plan.md](revenue-plan.md), and [security-hardening-plan.md](security-hardening-plan.md)) found that Celery was configured but had zero real tasks: `OutboxEvent` rows were recorded but never dispatched, and `apps.court_prep.services.due_reminders()` was correct but never invoked. This phase implements the roadmap's recommended first sprint.

Exit criteria: outbox events actually transition from `PENDING` to `PUBLISHED`/`FAILED`; due deadline reminders are actually emailed and marked `sent_at`; a registration email is never sent for a registration that rolls back.

### Implementation Status: IMPLEMENTED

Implemented: `apps.common.events` (`EventPublisher` protocol + `LoggingEventPublisher`, the same Null-provider pattern used everywhere else — a real broker adapter is a future drop-in) and `apps.common.tasks.dispatch_pending_outbox_events` (claims `PENDING` events one at a time via `select_for_update(skip_locked=True)` inside its own short transaction so concurrent workers can't double-process; publishes; sets `PUBLISHED`/`FAILED` after `MAX_RETRY_COUNT=5` retries). `apps.court_prep.tasks.dispatch_due_reminders` calls the existing `due_reminders()` and emails `deadline.matter.lead_lawyer.user.email` (extended `due_reminders()`'s `select_related` to include the lead lawyer's user — no change in results, just fewer queries). `apps.accounts.tasks.send_email_task` is a Celery `@shared_task(bind=True, max_retries=5)` wrapping the existing synchronous `deliver_email()`; `apps.accounts.services.register_user` (which is `@transaction.atomic`) enqueues it via `transaction.on_commit(...)` so a rolled-back registration never sends an email, while the non-atomic `create_password_reset` enqueues it directly. `CELERY_BEAT_SCHEDULE` in `config/settings/base.py` runs the outbox dispatcher every 60 seconds and the reminder dispatcher every 5 minutes; both tasks are auto-discovered by the existing `app.autodiscover_tasks()` in `config/celery.py`.

Validated: a `PENDING` outbox event is published and gets `published_at` set; a failing publisher increments `retry_count` and marks `FAILED` after 5 attempts; a due, unsent deadline reminder is emailed to the matter's lead lawyer and gets `sent_at` set; a registration's verification email is only sent once its transaction actually commits (verified using pytest-django's `django_capture_on_commit_callbacks` fixture — plain `@pytest.mark.django_db` tests never fire `transaction.on_commit` callbacks at all, since the test transaction is rolled back, not committed). Full backend suite (73 tests, up from 66), `ruff check .`, `mypy config tests` (the exact command CI runs), `manage.py check`, and the migration dry-run all pass.

Deferred: a real production email vendor (Azure Communication Services/SendGrid/SES/Postmark — only the async/retry wrapper around Django's vendor-agnostic email backend was built, selecting a vendor is purely an `EMAIL_BACKEND` configuration change); a `celery worker`/`celery beat` process in `docker-compose.yml` (not touched by this phase); a real external event broker behind `EventPublisher` (currently just logs); every other item in the market-upgrade roadmap's P0–P9 (production malware scanner/object storage, OCR/RAG production providers, Next Best Action Engine, Stripe, etc.) — this phase only closes the two "silently never happens" reliability gaps the audit flagged as the highest-value, lowest-risk first increment.

## Top Risks Before Coding

1. Incorrect tenant-scoped query discipline causing cross-firm access.
2. Matter permissions and ethical walls with ambiguous precedence.
3. Client portal serializers leaking internal fields.
4. Production document malware scanning and quarantine operations not being ready.
5. Session/MFA implementation errors or insufficient rate limiting.
6. Audit logs being mutable, incomplete, or containing sensitive data.
7. Outbox retries causing duplicate external effects without idempotency.
8. Premature legal-rule automation without validated sources and review.
9. AI provider use before authorization, source traceability, and retention rules exist.
10. Azure deployment, secret management, backups, and monitoring being treated as later details.

## Recommended Pre-Coding Decisions

1. Select the initial production region and legal entity/privacy counsel ownership.
2. Select email delivery, malware scanning, and object-storage providers for local and production environments.
3. Define the initial role catalog and which actors can approve emergency access.
4. Decide the first U.S. jurisdictions and practice areas to validate, rather than implying nationwide legal-rule coverage.
5. Confirm authentication policy: MFA enrollment timing, session lifetime, device limits, and support-access governance.
6. Confirm ownership of security monitoring, incident response, backups, and penetration testing.

## Phase 1A Entry Decision

Proceed only after the pre-coding decisions have owners and the Phase 0 architecture is approved. Phase 1A does not include identity, client, matter, document, or legal-pack implementation.