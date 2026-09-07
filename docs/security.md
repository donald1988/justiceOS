# Security Model

## Status

Phase 1B–1F identity, tenancy, matter, document, and frontend controls below are implemented (see [implementation-plan.md](implementation-plan.md)). Phase 1G hardening (dependency/container scans, a cross-cutting tenant-isolation sweep, a query-count performance baseline, and a logging/secret review) is in progress; remaining controls in this document are planned unless marked implemented in a phase delivery report.

## Security Principles

- Default deny; object identifiers never imply access.
- Backend policy decisions are authoritative; UI visibility is not authorization.
- Every tenant-owned write derives the organization from authenticated membership, never request input.
- Sensitive reads, writes, permission changes, exports, authentication, and emergency access create audit events.
- Privileged content is minimized in logs, events, notifications, analytics, and external-provider requests.

## Identity and Sessions

The custom user model uses email as the login identity. Passwords use Argon2id and Django password validators, with rate-limited login, reset, and verification flows. Sessions use secure, HttpOnly, SameSite cookies, rotation on authentication, revocation on logout/security action, and device/session history. TOTP MFA and one-time recovery codes are the Release 1 authentication target; secret material is encrypted at rest.

Email verification and password reset tokens are single-purpose, time-limited, hashed at rest, one-time use, and invalidated after use. Redirect targets use an allowlist. Suspicious-login hooks create security events and can require MFA or revoke active sessions.

## Data Handling

Classification values are `PUBLIC`, `INTERNAL`, `CONFIDENTIAL`, `PRIVILEGED`, and `HIGHLY_RESTRICTED`. Classification affects authorization, notification content, AI eligibility, export controls, and audit intensity. PII and privilege-bearing fields are omitted from logs by default.

Document processing uses quarantine storage, size and extension limits, MIME and magic-byte validation, checksum generation, malware scanning through an interface, authorization re-checks, encrypted permanent storage, and immutable metadata/version records. Storage paths are random and never returned to clients. Download URLs are short-lived, signed, scoped, and audited.

## Security Boundaries

| Boundary | Required Control |
|---|---|
| Tenant | Organization-scoped selectors and policies; cross-tenant security tests |
| Matter | Assignment, permission, ethical-wall, and classification checks |
| Client portal | Dedicated endpoint namespace, serializers, selectors, and policies |
| Documents | Matter/document permission plus processing state and share authorization |
| Support | No automatic privileged-content access; time-limited approved support workflow only |
| AI | Organization, matter, source, classification, jurisdiction, and policy filters before retrieval |
| Integrations | Provider interfaces, least-privilege credentials, egress allowlists, redacted telemetry |

## Security Engineering Gates

Every feature must document owner, tenant, allowed/denied actors, PII/privilege, audit requirement, client visibility, AI eligibility, data-region rule, UUID/IDOR behavior, and permission-change behavior. Security tests block release for cross-tenant access, client isolation, ethical wall bypass, escalation, IDOR, and session revocation.

## Deferred Controls

PostgreSQL RLS, enterprise SSO, hardware security keys, DLP, SIEM integration, and regional data planes are planned. Their absence must be recorded as residual risk, not represented as implemented protection.