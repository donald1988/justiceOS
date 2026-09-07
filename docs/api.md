# API Architecture

## Conventions

All application endpoints are versioned under `/api/v1/`. The public marketing site has no privileged API surface. The lawyer/staff platform and client portal use separate route namespaces and response contracts.

```text
/api/v1/auth/
/api/v1/organizations/
/api/v1/clients/
/api/v1/matters/
/api/v1/documents/
/api/v1/client-portal/matters/
/api/v1/client-portal/documents/
/api/v1/client-portal/messages/
/api/v1/client-portal/appointments/
/api/v1/client-portal/tasks/
/api/v1/client-portal/invoices/
```

## Request Lifecycle

Each request receives a request ID and accepts a correlation ID when valid. Authentication resolves a server-side session. Tenant context resolves from the active membership, then scoped selectors load the object, policies authorize the operation, services perform mutations inside transactions, and audit/outbox records are written where required.

## Contracts

- JSON request and response bodies use stable, explicit serializers.
- List endpoints have bounded pagination, allowlisted filtering and ordering, and select/prefetch plans to prevent N+1 access.
- Mutating operations validate optimistic-concurrency or idempotency requirements as relevant. Creation endpoints that can be retried support an `Idempotency-Key`.
- OpenAPI is generated with drf-spectacular and reviewed as a compatibility contract.
- Browser endpoints use CSRF protection. Rate limits apply by endpoint, account, session, and IP where appropriate.
- Internal and portal serializers are independently designed. Never expose a field merely because the underlying model has it.

## Errors

Production errors use a stable envelope and omit stacks, hidden identifiers, and policy details:

```json
{
  "error": {
    "code": "MATTER_ACCESS_DENIED",
    "message": "You do not have permission to access this matter.",
    "request_id": "uuid"
  }
}
```

Authorization responses avoid resource enumeration. Validation codes are documented; messages remain plain and actionable.