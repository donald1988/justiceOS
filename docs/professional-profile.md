# Professional Profile Architecture

## Status

Design only. `Organization.organization_type` (`INDIVIDUAL`/`LAW_FIRM`/future values) is implemented; the models below are not yet created. This document is the Phase 1C contract.

## Role vs. Professional Type

These two concepts are deliberately separate and must never be conflated:

| Concept | Answers | Governs |
|---|---|---|
| Authorization Role (`organizations.Role` + `Permission`) | What may this person do? | `document.upload`, `matter.update`, `client.view`, `ai.use`, ... |
| Professional Type (`ProfessionalType`) | What is this person's work optimized for? | Dashboard widgets, AI context, document/template suggestions, workflow recommendations |

A `LAWYER` role paired with `FAMILY_LAW_ATTORNEY` and a `LAWYER` role paired with `CRIMINAL_DEFENSE_ATTORNEY` can have identical permissions and completely different personalized workspaces. Professional type is never read by the permission/policy layer as a grant.

## Account Types

`Organization.organization_type` distinguishes:

- `INDIVIDUAL` — a solo practitioner's personal organization (for example "Sarah Williams Legal Practice"), created automatically at registration for individual sign-ups.
- `LAW_FIRM` — a firm/legal organization with owners, partners, staff, and clients.
- `LEGAL_DEPARTMENT`, `PUBLIC_DEFENDER`, `LEGAL_AID`, `OTHER` — reserved for later expansion; not exercised by Release 1 onboarding.

Both account types share the same `Organization` / `OrganizationMembership` / `Role` / `Permission` foundation; there is no parallel data model for individuals.

## Model Set (Phase 1C)

```text
User
  -> LegalProfessional (per organization membership)
       -> ProfessionalType (one primary type)
       -> ProfessionalPracticeArea (many, via PracticeArea)
       -> ProfessionalPreference (one, progressive/optional fields)
       -> ProfessionalCredential (many, bar admissions/licenses)
```

- `ProfessionalType`: `id`, `code`, `display_name`, `category`, `description`, `is_active`, `sort_order`, timestamps. Seed values include `CRIMINAL_DEFENSE_ATTORNEY`, `PERSONAL_INJURY_ATTORNEY`, `IMMIGRATION_ATTORNEY`, `FAMILY_LAW_ATTORNEY`, `CORPORATE_ATTORNEY`, `EMPLOYMENT_ATTORNEY`, `CIVIL_LITIGATION_ATTORNEY`, `REAL_ESTATE_ATTORNEY`, `BANKRUPTCY_ATTORNEY`, `ESTATE_PLANNING_ATTORNEY`, `TAX_ATTORNEY`, `IP_ATTORNEY`, `PUBLIC_DEFENDER`, `GENERAL_PRACTICE_ATTORNEY`, `PARALEGAL`, `LEGAL_ASSISTANT`, and non-attorney roles (firm administrator, compliance officer, billing administrator, investigator, expert witness, mediator, translator, other). Reference data, not authorization roles.
- `LegalProfessional`: `id`, `user_id`, `organization_id`, `professional_type_id` (primary type), `display_title`, `bio`, `primary_practice_area`, `years_of_experience`, `preferred_language`, `timezone`, `default_jurisdiction`, `onboarding_completed`, timestamps. Only `user_id`, `organization_id`, and a primary `professional_type_id` are required at creation; every other field is progressively completable and never blocks initial workspace access.
- `PracticeArea` / `ProfessionalPracticeArea`: a lawyer has one `primary_professional_type` but many practice areas (for example a civil litigation attorney also practicing employment and real estate law).
- `ProfessionalPreference`: `default_view`, `dashboard_layout`, `preferred_language`, `timezone`, `notification_preferences`, `preferred_document_categories`, `ai_response_style`, `default_matter_sort`, `calendar_preferences`, `court_reminder_preferences`. No behavioral profiling beyond what personalizes the product is stored.
- `ProfessionalCredential`: bar admissions/licenses/jurisdictional authority; supports future `ProfessionalAuthority`/`Country`/`Jurisdiction` linkage without hardcoding a single country's licensing model.

## Professional Capability Profile (Extension Point)

A `ProfessionalCapabilityProfile` (or equivalent configuration keyed by `ProfessionalType`) is the mechanism for personalization: default dashboard widgets, recommended matter/document templates, AI prompt profile, and court-preparation checklist defaults. It is expressed as data/configuration resolved at runtime, not `if professional_type == ...` branches scattered through the codebase. Only the foundation (the `ProfessionalType` reference table and the resolution hook) ships in Phase 1C; per-specialization templates are added incrementally afterward.

## Change Management

Updating `LegalProfessional.professional_type` (or adding practice areas) is expected over a career and must:

1. Never modify `Role`, `Permission`, `UserPermission`, or matter-level grants.
2. Be recorded as an audit event (`professional.type_changed`) per [security.md](security.md), because it changes personalization even though it cannot change authorization.
3. Preserve prior settings via `ProfessionalProfileHistory` (or equivalent audit metadata) rather than overwriting history destructively.
4. Trigger recalculation of recommended dashboard/workflow/AI-preference configuration only — never a permission recalculation.

## Client Separation

A client's authentication and profile are entirely separate from `LegalProfessional`. A client account can never acquire a `LegalProfessional` record, professional type, or internal role by any workflow; the client portal ([permissions.md](permissions.md)) uses its own principal type.
