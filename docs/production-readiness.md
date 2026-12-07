# Production Readiness Plan

Companion to [product-gap-analysis.md](product-gap-analysis.md) §I. This is the checklist to clear before JusticeOS handles real client/matter data in production. Ordered by dependency, not by document section number.

## 1. Celery: from "configured" to "actually used" — DONE (dispatch), OPEN (Compose process)

**Status update**: `apps/common/tasks.py::dispatch_pending_outbox_events` and `apps/court_prep/tasks.py::dispatch_due_reminders` are implemented and tested (`apps/common/tests/test_outbox_dispatch.py`, `apps/court_prep/tests/test_reminder_dispatch.py`), scheduled via `CELERY_BEAT_SCHEDULE` in `config/settings/base.py` (60s / 5min). `apps.common.models.OutboxEvent` rows now actually transition `PENDING` → `PUBLISHED`/`FAILED` (after `MAX_RETRY_COUNT=5`), and `due_reminders()` results are actually emailed and marked `sent_at`.

**Still open**: a `celery-beat` (and `celery worker`) process still needs to be added to `docker-compose.yml` — verify before assuming it exists; nothing in this sprint touched Compose.

## 2. Production email — PARTIALLY DONE

**Status update**: `apps/accounts/tasks.py::send_email_task` wraps `deliver_email()` in a Celery `@shared_task(bind=True, max_retries=5)` with retry-with-backoff via `self.retry(exc=exc)`. `apps/accounts/services.py` now enqueues via `transaction.on_commit(lambda: send_email_task.delay(...))` inside the atomic `register_user` (so a rolled-back registration never sends a verification email) and via a direct `.delay()` in the non-atomic `create_password_reset`.

**Still open**: selecting and configuring a real vendor (Azure Communication Services / SendGrid / SES / Postmark) via `EMAIL_BACKEND` — Django's backend abstraction already supports this without further application code changes; the remaining work is provisioning the account/API key and setting `DEFAULT_FROM_EMAIL`/DKIM/SPF for deliverability.

## 3. Production object storage

**Current state**: `apps/documents/storage.py::LocalDocumentStorage` wraps `django.core.files.storage.default_storage`, which is the local filesystem (`MEDIA_ROOT`) unless `DEFAULT_FILE_STORAGE`/`STORAGES` is reconfigured. The `DocumentStorageProvider` Protocol (`save`/`delete`/`open`) is already the correct seam.

**Plan**: implement an Azure Blob Storage adapter (`django-storages[azure]` or direct SDK) implementing the same three methods, selected via `get_storage_provider()` behind a settings flag — **zero changes needed in `apps.documents.services` or `views.py`**, this is purely an infrastructure swap. Confirm blob-level encryption at rest and a retention/lifecycle policy matching `docs/security.md`.

## 4. Production malware scanning — release blocker

**Current state**: `apps/documents/scanning.py::SignatureMalwareScanner` only recognizes the EICAR test string. This is explicitly a test fixture, not protection, and has been flagged as a release blocker since Phase 1E.

**Plan**: implement a real scanner behind the existing `MalwareScanner` protocol — options are a self-hosted ClamAV daemon (via `clamd` socket) or a cloud AV API. Preserve the existing state machine (`QUARANTINED` → scan → `AVAILABLE`/`REJECTED`) exactly; the master prompt also proposes adding `SCANNING` and `FAILED` as explicit transient/error states, which is a reasonable model change (needs a migration + a decision on what happens to `FAILED` uploads — retry vs. surface to the uploader). A document must never become downloadable/AI-accessible/portal-visible before `AVAILABLE`, which the current `has_document_access`/`client_can_access_document` + version-filtering pattern already enforces and must continue to enforce.

## 5. Secrets management

**Current state**: `python-dotenv` loads the repository-root `.env` in `config/settings/base.py`. `docs/deployment.md`/`docs/security.md` describe Azure Key Vault as the intended production mechanism, but no code integrates with it.

**Plan**: at deploy time (not in application code), resolve `DJANGO_SECRET_KEY`, `MFA_ENCRYPTION_KEY`, DB credentials, and any provider API keys from Key Vault into environment variables before the process starts (e.g. via an init container or a Key Vault CSI driver in whatever orchestrator is chosen) so application code's `os.getenv(...)` calls are unchanged.

## 6. Observability

**Current state**: structured JSON logging with request/correlation IDs exists (`config/logging.py`, `config/middleware.py`). No metrics, tracing, or dashboards exist.

**Plan**: add OpenTelemetry auto-instrumentation for Django + Celery + the MySQL driver, exporting to whatever backend is chosen (Azure Monitor / Prometheus+Grafana / etc.). Minimum viable metric set per master-prompt §66: API latency (per-endpoint), DB query latency, Celery queue depth and task failure rate, AI call latency/cost (`AIExecution` already has the raw data — this is just exporting it), search latency (once real search exists), upload failure rate, and a feed of security-relevant events (failed logins, revoked sessions, ethical-wall denials) for alerting.

## 7. Performance at scale

**Current state**: `backend/tests/test_performance_baseline.py` pins bounded query counts (≤12) for matter/document list endpoints regardless of row count — this is real and already prevents regression of the N+1 fixed in Phase 1G. It does not test behavior under large data volumes (10k+ documents, large matters) or concurrent AI/search load.

**Plan**: add load tests for large-matter document lists, bulk uploads, and (once real search/AI providers exist) concurrent AI job throughput and client-portal read latency under load. No page should synchronously load thousands of records — the existing `LimitOffsetPagination` (`PAGE_SIZE=50` in `REST_FRAMEWORK` settings) already provides this for list endpoints; verify it's applied everywhere a new list view is added.

## 8. Testing: Playwright + accessibility

**Current state**: `@playwright/test` is an installed frontend dependency (`frontend/package.json`) with **zero test files or Playwright config**. Accessibility is checked only via `eslint-config-next`'s bundled `jsx-a11y` lint rules — no `axe-core`, no keyboard-navigation tests, no manual screen-reader pass has ever been done.

**Plan**: add `playwright.config.ts` and an `e2e/` suite covering, at minimum, the flows listed in master-prompt §61 (register, login, MFA, onboarding, create client, create matter, upload document, ask AI, approve AI output, create court event, approve AI deadline, client portal, download document, upgrade subscription, tenant isolation). Wire `@axe-core/playwright` into the same suite for automated accessibility scanning on every one of those flows, and run the suite in CI (`.github/workflows/ci.yml`) alongside the existing `ruff`/`mypy`/`pytest`/`npm run lint`/`npm run build` gates. A manual screen-reader pass (NVDA/VoiceOver) on the critical flows should be scheduled once the automated suite is green, since automated a11y tools only catch a subset of real issues.

## 9. Security hardening checklist (cross-reference)

See [security-hardening-plan.md](security-hardening-plan.md) for the full breakdown; the production-blocking subset is:
- [ ] Real malware scanner (item 4 above)
- [ ] Production email (item 2 above) — needed for account-security notifications, not just deadline reminders
- [ ] Secrets in vault (item 5 above)
- [ ] SAST beyond ruff's `S` ruleset (e.g. CodeQL)
- [ ] DAST against a staging environment
- [ ] External penetration test
- [ ] Documented incident-response runbook (currently only `docs/threat-model.md`/`docs/security.md` describe the model, not an operational runbook)
- [ ] Disaster-recovery drill (a full restore-from-backup rehearsal, not just the `make db-backup`/`db-restore` capability already proven in Phase 1G)

## 10. Deployment / container maturity

**Current state**: both Dockerfiles pass `hadolint` and `trivy config` with 0 findings (Phase 1G); CI runs both scanners on every PR. Docker itself (the daemon) and `docker compose` are not installed on the primary dev machine used for this codebase, so the Compose stack has never been run end-to-end here, and no scan of an actual *built* image (as opposed to static Dockerfile analysis) has been performed. This should be validated in a CI runner or a machine with Docker before production deployment, not assumed to work from the static scans alone.

## Non-goals for this plan

Advanced intelligence features (agents, entity graphs, contradiction detection) are explicitly **not** production-readiness concerns — they are P2/P7 product features per [market-upgrade-roadmap.md](market-upgrade-roadmap.md) and should not be sequenced ahead of the items above.
