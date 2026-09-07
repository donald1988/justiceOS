# Threat Model

## Scope

Release 1 protects multi-tenant legal workspaces, restricted client portals, account sessions, matter metadata, and uploaded documents. The primary assets are privileged legal content, PII, credentials, permissions, audit history, and tenant boundaries.

## Trust Zones

1. Public browser and marketing site.
2. Authenticated lawyer/staff application.
3. Restricted client portal.
4. Django API and worker runtime.
5. PostgreSQL, Redis, object storage, and secret store.
6. Approved external providers through explicit adapters.

## Principal Threats and Mitigations

| Threat | Severity | Primary Mitigations | Verification |
|---|---|---|---|
| Cross-tenant IDOR | Critical | Scoped selectors, policies, UUIDs, tests | Firm A requests Firm B resources |
| Internal privilege escalation | Critical | Central RBAC, explicit deny, matter policy | Role and direct-permission adversarial tests |
| Client sees internal content | Critical | Portal-specific APIs and share state | Client/internal-note/document tests |
| Ethical wall bypass | Critical | Deny precedence, membership checks, audit | Wall member and emergency-access tests |
| Credential stuffing/brute force | High | Throttling, MFA, monitoring | Repeated-login tests |
| Session theft/replay | High | Secure cookies, session rotation/revocation | Revoke and reuse tests |
| Malicious upload | High | Quarantine, scanner adapter, validation | MIME, signature, infected-file tests |
| XSS/CSRF/open redirect | High | React escaping, CSP plan, CSRF, allowlists | API/browser security tests |
| Sensitive logs/events | High | Structured redaction, safe event payloads | Log and outbox contract tests |
| SSRF/provider abuse | High | No user-controlled fetches, egress controls | Adapter input validation tests |
| AI prompt injection/exfiltration | High | Retrieval filters, source traceability, review | Cross-matter retrieval tests when AI ships |
| Supply-chain compromise | High | Lockfiles, scans, pinned CI actions | Dependency/container scan |

## Abuse Cases

- A lawyer changes a URL UUID to another firm's client or document.
- An assigned staff member accesses a matter after an ethical wall adds an explicit deny.
- A client calls an internal endpoint directly or guesses an unshared document UUID.
- A compromised session remains usable after a password reset or session revocation.
- An upload claims a safe MIME type but has an executable or malformed signature.
- A support user attempts to access privileged matter data without an approved, expiring grant.

## Residual Risk

The largest early risks are authorization defects, insecure document handling, operational secret management, and incomplete production monitoring. Before production, perform independent application penetration testing, cloud configuration review, incident tabletop exercise, backup/restore test, and legal/privacy review.