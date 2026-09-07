# Internationalization and Data Regions

## Release 1 Boundary

Release 1 enables only the United States and `en-US` in production. This limitation is enforced through enabled legal-pack and jurisdiction configuration; unsupported countries are not shown as available workflows.

## Core Requirements

- Store time in UTC; store organization and user IANA timezones; render locale-aware dates and times.
- Store language as BCP 47 tags, currency as ISO 4217, phone numbers in normalized international form, and addresses in flexible structured fields.
- Keep display strings in frontend localization resources; do not embed legal terminology in component logic.
- Store country, jurisdiction, legal system, and data region as references, not U.S.-specific enumerations scattered through business code.
- Store data-region assignment on the organization; Release 1 accepts only the U.S. region.

## Data Region Model

`DataRegion` describes an allowed processing and storage region, rather than a cloud vendor resource. `Organization.home_region` controls placement policy. Provider adapters receive the region requirement and must reject unsupported routing. Cross-region access, backup, AI processing, and support access require documented policy before future regional rollout.

## Future Locales

The architecture anticipates `fr-FR`, `fr-CA`, `fr-SN`, `fr-CI`, and `fr-CM`, but no user-facing support is implemented or implied. Country onboarding requires independently validated legal, privacy, retention, terminology, and data-residency decisions.