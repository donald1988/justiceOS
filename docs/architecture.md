# JusticeOS Architecture

## Status

Phase 0 design baseline. No application code has been implemented.

## System Shape

JusticeOS will begin as a modular Django monolith with a separate Next.js web application. The system is U.S.-first for Release 1, but its core domain uses jurisdiction, legal-pack, locale, currency, and data-region abstractions so country-specific behavior is additive rather than a fork.

```mermaid
flowchart TB
    Web[Next.js web platform] --> API[Django REST API]
    API --> Domains[Domain modules and policy layer]
    Domains --> DB[(MySQL)]
    Domains --> Outbox[Transactional outbox]
    Outbox --> Workers[Celery workers]
    Workers --> Redis[(Redis)]
    Domains --> Storage[Storage provider interface]
    Domains --> Notify[Notification provider interface]
    Domains --> AI[AI provider interface]
```

The initial deployment uses MySQL 8.4+, Redis, worker processes, and object storage. Azure services are production adapters, not domain dependencies. Event Hubs, Kafka, Channels, Microsoft Fabric, full-text search, and mobile applications are planned integrations, not Release 1 components.

## Repository Boundaries

```text
justiceos/
  backend/          Django API, domain modules, workers, tests
  frontend/         Next.js application, UI features, Playwright tests
  infrastructure/   Container, Terraform, operational configuration
  docs/             Architecture, security, and delivery records
  .github/          CI workflows and dependency automation
```

Backend modules own their models, services, selectors, policies, serializers, views, events, and tests. A module may depend only on another module's documented service, selector, interface, or event contract. Direct cross-module model manipulation is prohibited except for stable identity and organization references.

Initial module dependency direction:

```text
common <- accounts <- organizations <- professionals
                                <- clients
                                <- jurisdictions
matters depends on organizations, clients, professionals, jurisdictions
documents depends on organizations, matters, audit, common storage interfaces
audit and outbox are cross-cutting write-only services
```

## Backend Conventions

- Python 3.12+, Django, Django REST Framework, MySQL 8.4+, Redis, Celery, and Celery Beat.
- UUID primary keys; UTC timestamps; explicit database constraints; `Decimal` or integer minor units for money.
- `services.py` owns mutations and transactional workflows; `selectors.py` owns tenant-scoped read queries; `policies.py` owns authorization decisions.
- Views and serializers translate HTTP only. Django signals are limited to technical framework wiring and never initiate business workflows.
- Dependency inversion is used at external boundaries: storage, malware scanning, notification delivery, AI, OCR, search, and identity federation.
- Each mutation emits an outbox event in the same database transaction and writes a security audit event when required.

## Runtime and Configuration

Settings are layered as `base`, `local`, `test`, and `production`. Configuration is environment-driven and validated at startup. Secrets live only in local secret stores for development and Azure Key Vault in production. No domain module reads environment variables directly.

The production process model is HTTP application workers, Celery workers, Celery Beat, MySQL, Redis, and object storage. Health endpoints distinguish liveness from dependency-backed readiness. Logging is structured JSON with request and correlation identifiers.

## Architecture Decisions

### ADR-001: Modular monolith

Decision: use one Django deployment with strict application boundaries.

Reason: Release 1 requires reliable transactions across tenancy, permissions, audit, outbox, matters, and documents.

Alternatives: microservices add independent scaling but impose distributed transactions, cross-service authorization, and higher operational cost too early.

Future impact: module interfaces and outbox events are the extraction seams for later services.

### ADR-002: Server-side session authentication

Decision: browser authentication uses secure, HttpOnly, SameSite cookies backed by server-side sessions.

Reason: it minimizes browser token exposure and fits the legal SaaS threat model.

Alternatives: browser-held JWTs are rejected for the primary web client because local storage and token replay increase risk.

Future impact: mobile and approved third-party integrations may use separately designed OAuth/OIDC flows.

### ADR-003: Organization-scoped data with application enforcement

Decision: tenant ownership is explicit on tenant-owned records and is enforced by scoped selectors and policies. MySQL has no native row-level security equivalent, so isolation is an application-layer guarantee backed by foreign keys and mandatory organization-scoped managers; see [mysql-architecture.md](mysql-architecture.md) and [multitenancy.md](multitenancy.md).

Reason: application enforcement is testable, portable, and does not depend on database-specific access-control features.

Alternatives: schema-per-tenant and database-per-tenant are not justified for Release 1.

### ADR-004: Legal packs instead of country forks

Decision: jurisdiction-specific behavior is versioned configuration and interfaces under legal packs.

Reason: global expansion must not duplicate the product or embed national legal rules in core code.

Future impact: the U.S. legal pack is the only enabled production pack at Release 1.

## Non-Goals for Release 1 Foundation

No Kafka/Event Hubs, real-time sockets, full trust accounting, payments, OCR, RAG, legal research, court filing, discovery, global deployment, or non-U.S. workflow implementation. Interfaces and data models may reserve extension points only where they directly protect future compatibility.