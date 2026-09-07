# Testing Strategy

## Test Layers

| Layer | Scope |
|---|---|
| Unit | Services, selectors, policies, validators, rule selection |
| Integration | PostgreSQL constraints, transactions, sessions, audit, outbox, storage adapters |
| API | Authentication, validation, pagination, filtering, authorization envelopes |
| Security | Cross-tenant, IDOR, escalation, ethical walls, client restrictions, session revocation |
| Frontend | Components, forms, loading/error/empty states, accessibility behavior |
| E2E | Critical lawyer and client journeys in Playwright |

## Release-Blocking Security Cases

- Firm A cannot access Firm B resources by UUID, nested route, filter, export, storage URL, event, cache, or background job.
- Lawyer A cannot read Lawyer B's unshared private matter or document.
- Client A cannot view Client B, internal notes, draft/unshared documents, or unapproved AI output.
- Ethical-wall deny wins over role and assignment grants; emergency access is justified, expiring, audited, and reviewable.
- Deactivated memberships and revoked sessions stop access.

## Tooling and CI

Backend uses pytest, pytest-django, factory_boy, Ruff, and MyPy. Frontend uses TypeScript checks, ESLint, Prettier, and Playwright. CI runs format/lint/type checks, unit/integration/security/API tests, dependency and container scans, builds, and migration validation. Test data contains no production legal content or secrets.

## Quality Gates

New access-controlled endpoints require positive and negative authorization tests. New tenancy-owned models require cross-tenant query tests. New document flows require quarantine/scanning failure tests. Each defect receives a regression test before closure.