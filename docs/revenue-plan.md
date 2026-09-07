# Revenue Plan

Companion to [product-gap-analysis.md](product-gap-analysis.md) §G. Covers completing JusticeOS's own SaaS billing (Stripe, entitlements), and building the **entirely separate** practice-side billing/time-tracking system law firms use to bill their own clients.

## Hard rule: two payment systems, never mixed (master-prompt §40)

`apps.billing` (added in Phase 8) is **JusticeOS's own subscription billing** — organizations pay JusticeOS for seats/plan tiers. This must never be conflated with **law-firm-to-client legal-fee billing** (invoices a firm sends its own clients for legal work). These need:
- Separate Django apps (`apps.billing` stays as-is; practice billing should be a new app, suggested name `apps.practice_billing`).
- Separate models/ledgers (no shared `Invoice` model between the two).
- Separate payment-provider configuration (JusticeOS's Stripe account for its own SaaS revenue is a different Stripe account/connected-account setup than however client trust/legal-fee payments are processed).
- Separate permissions (`organization.billing_manage` already exists for JusticeOS subscription management; practice billing needs its own permission codes, e.g. `practice_billing.manage`/`practice_billing.view`).
- Separate reporting surfaces.

## Part 1: Complete JusticeOS's own SaaS billing (`apps.billing`)

**Current state** (Phase 8, already implemented): `SubscriptionPlan` (FREE/SOLO/TEAM/ENTERPRISE, seeded via data migration), `OrganizationSubscription`, `NullPaymentProvider` behind a `PaymentProvider` Protocol, `enforce_seat_limit` (counts active members + pending invitations), `organization.billing_manage` permission. 66-test backend suite passes; verified live (upgrade/cancel/seat-limit-denial all work).

**Gap 1 — Stripe adapter.** Replace `NullPaymentProvider` with a real Stripe adapter implementing the same `PaymentProvider` Protocol (`start_subscription`/`cancel_subscription`) plus what the Protocol doesn't yet cover: Checkout session creation, Customer object management, upgrade/downgrade with proration, trial periods, payment-failure handling, and **signed webhook verification with idempotency** (Stripe webhook events must be deduplicated by event ID — do not process the same webhook twice). Do not store raw card data — Stripe Checkout/Elements handle that entirely off-platform, which is already implied by using Stripe at all but is worth stating as a hard constraint.

**Gap 2 — `matter_limit` is defined but never enforced.** `SubscriptionPlan.matter_limit` exists on the model today but nothing checks it (only `seat_limit` is enforced, via `enforce_seat_limit`). Add an equivalent `enforce_matter_limit` check at matter creation (`apps.matters.services.create_matter`), following the exact same function-local-import pattern used to avoid circular imports between `apps.organizations.services` and `apps.billing.services`.

**Gap 3 — Entitlements/Usage Service.** Today, plan gating is two ad hoc checks (`seat_limit`, soon `matter_limit`). Master-prompt §41 calls for a general `EntitlementService`/`UsageService` covering capabilities like `ai.rag`, `ai.advanced`, `court_readiness`, `smart_intake`, `billing`, `time_capture`, `firm_knowledge`, `white_label`, `sso`, `audit_export`, `api`, `storage`, `seats`, `matters`, `ocr_pages`. Recommended shape: a `PlanEntitlement` model (`plan` FK, `capability_code`, `limit` nullable) and a single `has_entitlement(organization, capability_code)` / `remaining_usage(organization, capability_code)` pair of functions that every feature gate calls — replacing scattered `if plan.seat_limit is not None and ...` checks with one consistent pattern. This should be built **before** white-label, SSO, or any other Enterprise-gated feature ships, so those features have something real to check against from day one instead of another ad hoc flag.

**Gap 4 — AI usage tracking / budgets.** `apps.ai.models.AIExecution` already records token/cost data per call (per the architecture doc — verify exact field names before building a dashboard on top). What's missing is aggregation: monthly usage, remaining allowance, usage by feature/user, and cost estimate, surfaced to firm admins. This is a reporting layer over existing data, not a new tracking mechanism — pair with the Entitlements service so an org can be capped on `ai.rag`/`ai.advanced` usage the same way it's capped on seats today.

## Part 2: Practice-side billing (new `apps.practice_billing`)

**New models**:
- `BillingRate` (per-professional or per-role hourly rate, organization-scoped).
- `TimeEntry` (matter-scoped, `duration_minutes`, `description`, `billable: bool`, `rate` snapshot at time of entry, `status: DRAFT | APPROVED | BILLED`).
- `Expense` (matter-scoped, reimbursable cost line items).
- `Invoice`/`InvoiceLineItem` (draft → approved → sent → paid/partial/overdue), referencing `TimeEntry`/`Expense` rows.
- Trust accounting is explicitly **out of scope** until legally validated per organization/jurisdiction (master-prompt §38) — do not build IOLTA-style trust ledgers speculatively.

**Authorization**: matter-scoped resources (`TimeEntry`, `Expense`) reuse `has_matter_access` exactly like documents/court-prep/AI — no new policy model. Invoice visibility to the client happens through the **client portal** (see [client-experience-plan.md](client-experience-plan.md)), using the same "dedicated narrow serializer" discipline as everything else portal-facing — a client must see their invoice/payment status, never internal rate/cost/margin data.

## Part 3: Suggested time capture

**New model**: `SuggestedTimeEntry` (matter-scoped, `activity_type` — Document Review / Matter Research / Client Communication / Court Preparation / Drafting / Meeting / AI-assisted research — `duration_estimate_minutes`, `source_signal` reference, `status: SUGGESTED | APPROVED | EDITED | REJECTED`).

**Inference source**: derived from activity signals that already exist in this codebase — `AuditEvent` (document views, matter access), `AIExecution` (AI-assisted research time), and document upload/review timestamps. This does not require new instrumentation for the *first* version; it requires an aggregation job (Celery task) that periodically scans recent activity per matter/user and proposes entries.

**Hard rule**: a `SuggestedTimeEntry` **never** automatically becomes a billable `TimeEntry` — it requires an explicit Approve/Edit/Reject action by the attorney/staff member, mirroring the `AIApproval`/`DeadlineApproval` pattern exactly (master-prompt §37 — "Never automatically bill").

## Part 4: Financial/analytics reporting

Firm-level reports (unbilled time, collections, revenue by matter/practice-area, AI cost) are a read-model over Parts 1–3's data — sequence this last, since it has nothing to aggregate until time entries/invoices exist.

## Build order

1. Entitlements/Usage Service (Part 1, Gap 3) — do this before Stripe, so Stripe's plan-change webhook handler has a real entitlement system to update rather than another ad hoc flag.
2. Stripe adapter (Part 1, Gap 1) + `matter_limit` enforcement (Gap 2).
3. `apps.practice_billing` core models (`BillingRate`/`TimeEntry`/`Expense`/`Invoice`) — ship manual time entry and invoicing before automation.
4. Suggested time capture (Part 3) — depends on #3 existing as the approval target.
5. Client-facing invoice/payment view in the portal (depends on [client-experience-plan.md](client-experience-plan.md) portal work) — this is the last step since it's the only piece touching a second, separate payment provider integration for client-facing legal-fee payments (which may not even be Stripe — that choice is independent of JusticeOS's own subscription Stripe account).
6. Financial analytics/reporting.
