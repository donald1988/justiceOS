# Multi-Tenancy and Client Isolation

## Tenant Model

The primary tenant is `Organization`. A user may have multiple memberships but every authenticated request selects one active membership. A client belongs to an organization and may participate in one or more matters only within that organization. Platform identity does not confer access to tenant data.

## Enforcement Strategy

1. Middleware resolves request ID, authenticated user, and active organization membership.
2. Views call only organization-aware selectors that apply `organization_id` before resource lookup.
3. Services derive organization from the resolved context, not payload values.
4. Policies evaluate membership, role, matter permissions, ethical walls, classification, and portal rules.
5. Database foreign keys and validation prevent cross-organization relationships.
6. Tests exercise guessed UUIDs and direct endpoint access across tenants.

Querysets are built from an explicit scope object rather than a global mutable tenant variable. Background jobs must carry a minimal immutable tenant context and re-authorize the target resource before execution.

## Isolation Invariants

- No tenant-owned selector has an unscoped public method.
- Nested resources are loaded through parent ownership, not only child UUID.
- Serializers ignore tenant fields provided by clients.
- Cache keys, storage keys, search indexes, exports, notification jobs, and AI retrieval filters include organization scope.
- Membership deactivation invalidates future access immediately; long-running work rechecks permissions before sensitive processing.

## MySQL Tenant Enforcement

MySQL has no row-level-security equivalent, so isolation is not a database access-control feature; it is an application guarantee. Every tenant-owned table has a non-null `organization_id` foreign key, every scoped manager filters on it before any other predicate, and composite indexes lead with `organization_id`. See [mysql-architecture.md](mysql-architecture.md) for index and query-pattern detail. Views or stored procedures may be evaluated later as an additional defense-in-depth layer, but they cannot replace application policies because client sharing, ethical walls, and resource classification require business-level decisions.

## Client Isolation

Clients are external actors. They cannot enumerate organization resources, users, participants, notes, internal document states, AI drafts, or billing beyond their approved invoices. Client views use portal-specific query contracts and fields, including intentionally simplified status language.