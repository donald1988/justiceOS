# Event and Outbox Architecture

## Transactional Outbox

Every domain mutation that needs asynchronous handling creates an `OutboxEvent` in the same PostgreSQL transaction as its state change. The outbox dispatcher is a Celery task that claims, publishes, retries, and marks events without exposing privileged document contents.

Required fields: ID, organization, event type, version, actor, resource type/ID, matter, correlation/causation IDs, minimal payload, classification, occurred/published timestamps, status, retry count, and last error.

## Event Rules

- Event type names are stable and versioned, for example `matter.created` and `document.uploaded`.
- Payloads contain references and non-sensitive metadata; consumers re-authorize/reload sensitive data.
- Consumers are idempotent using event IDs and consumer-side deduplication.
- Retry policy uses bounded exponential backoff and a monitored failure state; no silent infinite retry.
- Publishing never blocks the primary transaction.
- Audit events are not replaced by outbox events; audit records describe actor activity and security outcomes.

## Evolution

Release 1 dispatches from Django to Celery. A future publisher may forward the same durable event contract to Azure Event Hubs or Kafka. No broker-specific types enter core domain services.