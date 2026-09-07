# Jurisdiction Architecture

## Model

`Country`, `Jurisdiction`, `LegalSystem`, `CourtSystem`, `Court`, `Language`, `Currency`, and `DataRegion` are platform-managed foundations. Jurisdictions form an adjacency-list hierarchy with an optional parent.

Example enabled hierarchy:

```text
US
  US-FED
  US-GA
  US-NY
  US-CA
```

The hierarchy supports future supranational and national layers, including OHADA. It does not encode legal applicability by itself.

## Matter Jurisdictions

`MatterJurisdiction` links a matter to one or more jurisdictions with a purpose such as primary, secondary, governing law, court, or regulatory. One active primary jurisdiction is required for a Release 1 matter. Legal conclusions, rule selection, filing behavior, and jurisdiction-specific templates must identify the relevant jurisdiction and active rule/pack version.

## Legal Rules

`LegalRule` has jurisdiction, type, practice area, authority, source reference, effective dates, status, and human-review requirement. `LegalRuleVersion` captures controlled version history. Calculations record inputs, selected rule version, result, timestamp, reviewer, and approval state. No national behavior appears as arbitrary country conditionals in business logic.

## Release Policy

The U.S. legal pack is the only planned enabled pack. States, courts, procedural rules, and credentials become available only after validated reference data and workflows exist. France, Quebec/Canada, OHADA, and other jurisdictions remain architecture-only.