# Client Experience Plan

Companion to [product-gap-analysis.md](product-gap-analysis.md) §E/§F. Covers Client Portal 2.0, white-labeling, smart intake/CRM, e-signature, calendar, and onboarding. Every new client-facing surface must follow the pattern already established by `apps.portal`: **dedicated policies/selectors/serializers, never a reused internal one**, because a portal user has zero `OrganizationMembership` and must never see internal-only fields (classification, internal notes, uploader identity, lead-lawyer FK).

## What already exists (preserve exactly)

- `apps/portal/` — no models of its own, a dedicated read namespace over `ClientPortalAccess`/`MatterParticipant.is_portal_visible`/`DocumentShare`. `has_portal_access`/`client_can_view_matter` in `apps/portal/policies.py`; reuses `apps.documents.policies.client_can_access_document` unchanged for document visibility.
- Portal-specific serializers (`PortalClientSerializer`/`PortalMatterSerializer`/`PortalDocumentSerializer`) are deliberately narrower than internal ones.
- `PortalDocumentDownloadView` (Phase 8) streams only `AVAILABLE` versions through the same authorization gate as viewing.
- `/portal/accept` → `/login` → auto-redirect to `/portal` for membership-less users already works end-to-end.

## Gap 1: Portal is read-only — no client upload

**Current state**: `apps/documents/views.py::DocumentUploadView` is internal-only (`_active_membership` + `document.upload` permission) — there is no portal equivalent, so a client cannot upload anything today, which blocks Document Requests entirely.

**Plan**: a `PortalDocumentUploadView` mirroring the internal one but gated by `has_portal_access` instead of `_active_membership`/`has_permission`. It should still run through the exact same `upload_document()` service (checksum + malware scan + `QUARANTINED`→`AVAILABLE`/`REJECTED`) — no parallel upload pipeline. Uploaded-by-client documents likely need a distinct default classification/category so internal staff can tell client-submitted documents apart from firm-generated ones at a glance (a `source` field on `Document`, or reuse of `uploaded_by` pointing at the client's portal user, needs a small model decision — write this as an ADR per master-prompt §73 since it touches document security).

## Gap 2: Document Requests

**New models**: `DocumentRequest` (matter-scoped, created by internal staff, has a title/description/due date) and `DocumentRequestItem` (one requested item within a request, `status: REQUESTED | UPLOADED | UNDER_REVIEW | ACCEPTED | REPLACEMENT_REQUIRED | OVERDUE`). Portal view shows "7/10 complete" style progress (a computed property over item statuses, following the same pattern as `CourtPreparation.readiness_percentage` — never stored).

**Flow**: internal staff creates a request → portal surfaces it → client uploads via Gap 1's new endpoint, matched to a specific `DocumentRequestItem` → internal staff reviews and accepts/rejects → status updates. Notifications (client reminder, lawyer notified of upload) depend on [production-readiness.md](production-readiness.md)'s email/Celery Beat work.

## Gap 3: Secure Messaging

**New app** (`apps.messaging` or similar), scoped by matter (lawyer↔client) and separately for internal team conversations. Needs:
- Its own policy layer: matter-scoped messages reuse `has_matter_access` for internal participants and `has_portal_access`/portal-visible-participant checks for client participants — do not build a third authorization mechanism.
- Attachments reuse `apps.documents` upload/download exactly (a message attachment is just a `Document` with a `DocumentShare` or equivalent link, not a separate file-storage path).
- Read receipts and mention/assignment are pure metadata on the message model.
- **Email/SMS notification bodies must never contain privileged message content** — a notification says "You have a new secure message in Smith v. ABC" and links into the app, never quotes the message (master-prompt §29).
- Full audit trail via the existing `record_audit_event` pattern.

## Gap 4: Calendar

**New app** or extension of `apps.court_prep`, unifying `CourtEvent`, `Deadline`, client meetings, consultations (once CRM exists), and tasks into one queryable view per user/organization. Ship an internal-only unified calendar view first (a read-model over existing + new event sources); Outlook/Google two-way sync is a separate, later integration (see integrations framework in [product-gap-analysis.md](product-gap-analysis.md) §H) and should not block the internal calendar's initial value.

## Gap 5: White-label portal

Firm/Enterprise-tier feature (gated via Entitlements, see [revenue-plan.md](revenue-plan.md)): logo, brand colors, welcome message, contact details on the `frontend/app/portal/` shell. Custom domain is a later, infra-heavy addition (DNS/cert provisioning) and should be sequenced last within this feature. **Constraint from master-prompt §23**: custom styling must never be allowed to compromise accessibility or the portal's existing security posture (e.g. no arbitrary CSS/JS injection — brand customization should be a constrained set of theme tokens, not free-form CSS).

## Gap 6: E-signature

Provider abstraction (`ESignatureProvider` Protocol, `Null*` adapter first — same pattern as every other external integration in this codebase) with a future DocuSign/Adobe Sign adapter. Packet workflow combines engagement agreement + intake forms + client authorization + appointment + payment where applicable. **Do not build a custom cryptographic signature system** — this is explicitly out of scope per master-prompt §28.

## Gap 7: Smart Intake / CRM

Covered in depth as its own P4 growth-tier item in [product-gap-analysis.md](product-gap-analysis.md) §F; the client-experience-relevant piece here is that the intake **session** itself (the form the prospective client fills out) is a portal-adjacent, pre-`ClientPortalAccess` surface — an intake respondent does not yet have a `Client`/`ClientPortalAccess` row, so it needs its own lightweight, token-based access pattern (similar to `OrganizationInvitation`'s hashed-token model) rather than reusing portal authorization, since there's no client relationship to authorize against yet.

## Gap 8: Onboarding polish + demo matter

**Current state**: the onboarding wizard (`frontend/app/onboarding/page.tsx`) covers account type → professional type → practice areas → workspace entry, wired to the real backend. It stops short of walking the user through creating a first client/matter/document/AI question in one guided flow. `seed_demo_data` (a management command) already builds a full synthetic scenario (org, matter, documents, AI outputs, court event, deadlines) using only synthetic data — this is the right raw material for a self-service "load a demo matter" onboarding step, but today it's an operator-run script, not an in-app action.

**Plan**: extend onboarding with a guided "create your first client → matter → upload a document → ask AI" sequence (client + matter creation views already exist; this is UI sequencing, not new backend), and add an optional "Show me a demo matter first" button that triggers the equivalent of `seed_demo_data`'s scenario scoped to the new organization (needs a callable service version of the management command's logic, not a shell-out to `manage.py`).

## Explicit non-goals for this plan

- Client-facing invoice viewing/payments is covered in [revenue-plan.md](revenue-plan.md) and must use a **separate** payment ledger from JusticeOS's own subscription billing (`apps.billing`) — never mix the two, per master-prompt §40.
- Conflict checking and lead qualification logic live in the CRM/growth tier, not here — this plan only covers the client-facing surfaces (intake session access), not the internal qualification workflow.
