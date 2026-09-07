# Security Hardening Plan

Companion to [product-gap-analysis.md](product-gap-analysis.md) §H/§I and [production-readiness.md](production-readiness.md). Covers the Security Center, AI Trust Center, Security Score, trust/security public pages, and the pre-production hardening checklist. This plan assumes — and must not weaken — the authorization architecture already in place across every phase.

## Existing security architecture (do not refactor without an ADR)

Per master-prompt §70/§73, any change to these requires a documented ADR before implementation:

- `apps.matters.policies.has_matter_access` — single resolution point for matter access (ethical-wall denial > unexpired explicit deny/allow > active temporary grant > active assignment).
- `apps.documents.policies` — internal access reuses `has_matter_access`; client access requires both portal-visible `MatterParticipant` and an active `DocumentShare`.
- `apps.ai.services.ask_matter_question`'s pre-filter/re-filter double-check against a `SearchProvider`.
- `apps.portal.policies` — dedicated, narrower authorization for the zero-organization-membership client-portal principal.
- `apps.audit.services.record_audit_event` — immutable, tenant-scoped audit trail.
- `apps.common.services.record_outbox_event` — transactional outbox (creation side is solid; dispatch side is missing, see [production-readiness.md](production-readiness.md) §1).
- Session revocation (`SessionRevocationMiddleware` + `UserSession`), Argon2id password hashing, TOTP/recovery codes (Phase 1B).
- Tenant isolation cross-cutting suite: `backend/tests/test_tenant_isolation.py`.

## 1. Security Center (new admin-facing read surface)

**Data already exists for most of this** — this is primarily an aggregation/UI layer, not new tracking:

| Security Center panel | Data source (already exists) |
|---|---|
| MFA adoption | `apps.accounts` TOTP enrollment models (Phase 1B) |
| Active sessions | `apps.accounts.models.UserSession` |
| Suspicious/failed logins | Phase 1B's persisted login attempts + suspicious-login audit events |
| External shares | `apps.documents.models.DocumentShare` |
| Downloads | **Gap**: `DocumentDownloadView`/`PortalDocumentDownloadView` (Phase 8) do not currently emit an audit event on download — add `record_audit_event(action="document.downloaded", ...)` to both views |
| Exports | `apps.audit`'s existing audit-export endpoint (Phase 1B) |
| Permission changes | `apps.organizations.models.UserPermission` change history — **gap**: `set_direct_permission` in `apps.organizations.services` does not currently call `record_audit_event`; add it |
| Ethical walls | `apps.matters.models.EthicalWall`/`EthicalWallMembership` |
| Emergency access | `apps.matters.models.EmergencyAccessRequest` |
| AI access | `apps.ai.models.AIExecution` |
| Security alerts | New: a simple rules layer over the above (e.g. "N failed logins in an hour", "MFA not enrolled after N days") — start with a handful of concrete rules, not a generic alerting engine |

**Plan**: build as a read-only aggregation view/API (`apps/organizations` or a new small `apps.security_center` app), gated by a new `organization.security_view` permission (distinct from the existing `organization.security_manage`, which governs changing settings, not viewing them).

**Two real gaps to close first**: audit events are missing on document download and on permission changes (table above) — fix these before building the Security Center UI, since the UI is only as good as the underlying audit trail.

## 2. Security Score

**Constraint (master-prompt §48, non-negotiable)**: must represent **configuration completeness only** — e.g. "MFA enforcement ✓, backup verification ✓, inactive sessions ⚠, external shares ⚠ → Configuration: 84%". **Never** present this as a breach-risk probability or any kind of security guarantee. Implement as a simple weighted checklist over Security Center data (MFA enforcement policy set, no long-idle sessions, no stale external shares, etc.) with the score's definition documented directly next to wherever it's displayed in the UI, so it can never be misread as a risk score.

## 3. AI Trust Center

Admin page showing: enabled AI providers/models, allowed features, AI usage (see [revenue-plan.md](revenue-plan.md) Part 1 Gap 4), AI cost, AI approvals (`apps.ai.models.AIApproval` — already exists), allowed data classifications, retention policy, recent AI events (`AIExecution`). Enterprise tier can restrict which models are available — this is an Entitlements-gated configuration (see [revenue-plan.md](revenue-plan.md) Gap 3), not a new authorization mechanism.

## 4. `/trust` and `/security` public pages

Content-only work (no backend dependency) explaining actual controls: MFA, encryption, tenant isolation, matter permissions, ethical walls, audit logs, AI governance (the pre-filter/re-filter pattern is a genuine, explainable differentiator), file security, backups, incident-response architecture. **Constraint (master-prompt §56, non-negotiable)**: never claim SOC 2, ISO 27001, HIPAA, FedRAMP, or similar unless actually achieved and independently validated — as of this audit, none of these have been pursued, so the page must describe controls in plain language, not compliance-framework badges.

## 5. Pre-production hardening checklist

Consolidated from [production-readiness.md](production-readiness.md); reproduced here as the security-specific subset with current status:

| Item | Status | Notes |
|---|---|---|
| Real malware scanner | STUB | Release blocker — see [production-readiness.md](production-readiness.md) §4 |
| Production email provider | STUB | Needed for account-security notifications (password reset, suspicious login), not just deadline reminders |
| Secrets in vault (not `.env`) | PARTIAL | Azure Key Vault referenced in docs, not wired |
| Container image/config scanning | IMPLEMENTED | `hadolint` + `trivy config` in CI (Phase 1G); no scan of an actual *built* image yet |
| Dependency scanning | IMPLEMENTED | `pip-audit` + `npm audit` in CI (Phase 1G) |
| SAST | PARTIAL | Only ruff's `S` (bandit-style) ruleset; add a dedicated SAST tool (e.g. CodeQL) |
| DAST | MISSING | Needs a staging environment |
| External penetration test | MISSING | **BLOCKED** on vendor/budget — schedule only after the storage/email/malware stubs above are resolved, per [market-upgrade-roadmap.md](market-upgrade-roadmap.md) |
| Backup/restore | IMPLEMENTED | `dumpdata`/`loaddata` proven live (Phase 1G); binary `mysqldump` path unexercised (no Docker/mysql CLI on primary dev machine) |
| Disaster-recovery drill | MISSING | A full restore-from-scratch rehearsal, distinct from the backup/restore capability above |
| Incident-response runbook | MISSING | `docs/threat-model.md`/`docs/security.md` describe the threat model, not an operational runbook |
| MFA enforcement policy | PARTIAL | TOTP enrollment exists (Phase 1B); no organization-level "MFA required" enforcement policy found |

## 6. RAG-specific security notes (cross-reference)

See [rag-production-plan.md](rag-production-plan.md) "Gap 4: Search backend" for the requirement that any external search index carry the same security metadata (`organization_id`/`matter_id`/`document_id`/`document_version_id`/`classification`/`portal_visibility`/`index_version`) as `SearchChunk`, and that authorization scoping happen at the search-query level, not only via Django's post-hoc re-filter (which must remain as defense in depth regardless).

## 7. Firm Knowledge security note (cross-reference)

See [product-gap-analysis.md](product-gap-analysis.md) §C and [ai-agent-plan.md](ai-agent-plan.md) — `FirmKnowledgeItem` must require an explicit publish/approval action per item; there must be no code path that indexes a private matter's content into a firm-wide index automatically.

## Recommended sequencing

1. Close the two audit-trail gaps (document downloads, permission changes) — cheap, and the Security Center is worthless without them.
2. Real malware scanner + production email + secrets vault (shared with [production-readiness.md](production-readiness.md) P0).
3. Security Center + Security Score (pure aggregation, no new authorization surface — safe to build early).
4. SAST (CodeQL) added to CI.
5. `/trust`/`/security` pages (marketing-adjacent, no code dependency — can happen any time, but should not overstate compliance status).
6. DAST + external pentest, only once the above are done.
7. AI Trust Center (depends on AI usage tracking from [revenue-plan.md](revenue-plan.md)).
