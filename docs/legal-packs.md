# Legal Pack Architecture

## Purpose

A legal pack is a versioned, governed set of jurisdiction-specific configuration and adapters layered on the JusticeOS core. It prevents country forks and preserves traceability for legal behavior.

## Composition

A pack may define jurisdictions, courts, credential authorities, terminology, legal-rule sets, deadline rules, retention and privacy policies, document requirements, templates, billing/tax configuration, localization resources, research sources, and integration adapters.

```text
JusticeOS Core
  + US Legal Pack v1
  + enabled jurisdiction configuration
```

Future packs such as France, Quebec, and OHADA use the same extension model. OHADA may contain common rules plus national overrides; precedence must be declared explicitly per rule type.

## Lifecycle

`DRAFT -> REVIEW -> APPROVED -> ACTIVE -> RETIRED`. A pack and each legal rule are immutable once active; changes create a new version with effective dates, source authority, reviewer, approval record, and migration/compatibility notes. Activation is guarded by platform-level change control and feature flags.

## Boundaries

Legal packs may supply data, policy configuration, templates, and approved integration adapters. They may not bypass core tenancy, authorization, audit, classification, data-region, or AI safety controls. Pack code, if later necessary, uses declared interfaces and is security-reviewed.