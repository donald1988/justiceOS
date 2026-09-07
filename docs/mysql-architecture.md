# MySQL Architecture

## Status

Implemented for Release 1. MySQL is the primary transactional database; PostgreSQL is not used.

## Driver and Version

- Database: MySQL 8.4+ in Docker Compose and production (local developer machines may run a compatible 8.0.x server during development).
- Driver: `mysqlclient` (`django.db.backends.mysql`), the mature, production-grade C-extension driver for Django.
- Storage engine: InnoDB for all application tables (Django's MySQL backend default).

## Charset and Collation

All databases, tables, and columns use `utf8mb4` so international names, addresses, and legal text are stored correctly. Django's MySQL backend creates tables with `utf8mb4` and the server-configured default collation (`utf8mb4_0900_ai_ci` on MySQL 8). Collation is not overridden per-column unless a future case-sensitive comparison need is identified.

## Identifiers

Public/API identifiers are UUIDs using Django's `UUIDField`, stored as `char(32)` by the MySQL backend. This keeps the ORM portable and avoids leaking sequential integers. `BINARY(16)` storage is a possible future optimization for very large tables but is not adopted now to keep the schema and tooling simple.

## Foreign Keys and Constraints

Every tenant-owned and relationship table declares explicit foreign keys (`on_delete=CASCADE/PROTECT/SET_NULL` chosen per business meaning, never a bare default). `UniqueConstraint` and composite indexes are declared in `Meta.constraints`/`Meta.indexes` rather than enforced only in application code. MySQL `CHECK` constraints (supported since 8.0.16) are used where they capture invariants InnoDB can enforce cheaply (for example non-negative amounts); complex cross-field invariants remain application-validated.

## Transactions and Isolation

Django's MySQL backend uses InnoDB's default `REPEATABLE READ` isolation level. Mutating flows that read-then-write (invitation acceptance, permission changes, outbox emission) use `transaction.atomic()` with `select_for_update()` on the row being changed, matching the pattern already used in `apps.organizations.services`. Optimistic locking (a `version`/`updated_at` compare-and-swap) is reserved for high-contention aggregates (for example concurrent document processing status) and is introduced when that need appears, not speculatively.

## Connection Handling

`CONN_MAX_AGE = 60` (persistent connections) is configured in `base.py` to avoid a new TCP/TLS handshake per request under the development server and WSGI/ASGI workers. A connection pooler (for example ProxySQL) in front of MySQL is a production scaling option evaluated later; it is not required for Release 1 traffic.

## JSON Usage

MySQL's native `JSON` column type is reserved for flexible, non-critical secondary metadata: AI provider response metadata, feature-flag configuration payloads, and non-critical event metadata. Core relational entities (users, organizations, memberships, permissions, professional types, matters, deadlines) always use normalized columns and tables, never a single JSON blob.

## Money

Monetary amounts use an integer minor-units column (`amount_minor_units`) paired with an ISO `currency_code`, as already declared in [data-model.md](data-model.md). This avoids floating-point rounding error and is equivalent in safety to a `DECIMAL(19,4)` column; the minor-units convention is the one Release 1 implements consistently.

## Timestamps

All timestamps are UTC `DateTimeField`s (`auto_now_add`/`auto_now` where appropriate), stored by the MySQL backend as `DATETIME(6)` (microsecond precision) with `USE_TZ = True`. No naive datetimes are persisted.

## Migration Strategy

Django migrations are the single source of schema truth. For changes to tables expected to hold significant rows, use an expand/migrate/contract sequence: (1) add new nullable columns/tables, (2) backfill and dual-write, (3) switch reads, (4) drop old columns in a later migration. Every migration is reviewed for MySQL-specific cost (large table `ALTER TABLE` rewrites, missing `ALGORITHM=INSTANT/INPLACE` eligibility) before merge; none are assumed to be free.

## Backup Strategy

Local development relies on the Docker named volume (`mysql_data`) and is not a backup. Production uses the managed MySQL service's automated backups (point-in-time recovery via binary logs) plus periodic logical (`mysqldump`) exports for portability and disaster-recovery testing, per [deployment.md](deployment.md).

## Tenant Query Patterns

Every tenant-owned table's composite indexes lead with `organization_id` (for example `organization_id + status`, `organization_id + created_at`), matching [multitenancy.md](multitenancy.md). Scoped managers/querysets apply the `organization_id` filter before any other predicate, so no query can be issued unscoped by accident.
