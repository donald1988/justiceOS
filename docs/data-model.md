# Domain and Data Model

## Modeling Rules

- UUID primary keys; `created_at` and `updated_at` in UTC; actor and organization references where applicable.
- Tenant-owned models contain a non-null `organization` foreign key and indexes matching scoped access patterns.
- Money is `amount_minor_units` plus ISO `currency_code`; no floating-point amounts.
- Addresses, phones, locale, timezone, country, and jurisdiction remain international-ready.
- Archival, retention protection, legal hold, and permanent deletion are separate states/workflows.

## Core Aggregates

| Aggregate | Release 1 scope | Ownership |
|---|---|---|
| Accounts | User, profile, sessions, MFA, recovery, login attempts | Platform identity |
| Organizations | Organization, office, membership, role, invitation | Organization |
| Professionals | LegalProfessional, credential, authority, practice area | Organization |
| Clients | Client, contacts, addresses, consent, portal access | Organization |
| Matters | Matter, participants, assignments, permissions, notes, tags, ethical walls | Organization |
| Documents | Document, version, category, checksum, processing job, share | Organization/matter |
| Operations | AuditEvent, OutboxEvent, FeatureFlag, subscription | Platform or organization |
| International | Country, Jurisdiction, LegalPack, LegalRule, DataRegion | Platform-controlled reference data |

## Key Relationships

```mermaid
erDiagram
    ORGANIZATION ||--o{ ORGANIZATION_MEMBERSHIP : has
    USER ||--o{ ORGANIZATION_MEMBERSHIP : joins
    ORGANIZATION ||--o{ CLIENT : owns
    ORGANIZATION ||--o{ MATTER : owns
    CLIENT ||--o{ MATTER_PARTICIPANT : participates
    MATTER ||--o{ MATTER_PARTICIPANT : includes
    MATTER ||--o{ MATTER_ASSIGNMENT : assigns
    MATTER ||--o{ DOCUMENT : contains
    DOCUMENT ||--o{ DOCUMENT_VERSION : versions
    MATTER ||--o{ ETHICAL_WALL : protects
    JURISDICTION ||--o{ MATTER_JURISDICTION : applies
    MATTER ||--o{ MATTER_JURISDICTION : governed_by
    ORGANIZATION ||--o{ AUDIT_EVENT : records
    ORGANIZATION ||--o{ OUTBOX_EVENT : emits
```

## Invariants

- An active membership is required for organization-scoped actions.
- A matter belongs to exactly one organization; all clients, assignments, documents, permissions, and walls attached to it must belong to that organization.
- Explicit matter deny overrides inherited organizational access; ethical wall denial overrides all routine matter grants.
- A portal client can view only approved participant matters and explicitly shared documents.
- Document versions are append-only; published document content is not stored in outbox payloads.
- Audit events are append-only through application behavior and have no standard update/delete endpoint.
- A jurisdiction may have a parent, but hierarchy alone does not grant legal-rule applicability without an explicit rule-selection policy.

## Reference Data Governance

Countries, currencies, languages, data regions, jurisdictions, legal packs, legal rules, and courts are platform-managed reference data. Legal packs and rules are versioned, effective-dated, auditable, and subject to human validation before activation.