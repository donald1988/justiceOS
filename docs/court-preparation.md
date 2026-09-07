# Court Preparation Architecture

## Status

Phase 6 foundation implemented: `apps.court_prep` provides the `CourtEvent`/`CourtPreparation`/`CourtPreparationItem`/`Deadline`/`DeadlineReminder`/`DeadlineApproval` models and API below. The daily lawyer brief, profession-aware checklist templates, and actual Celery Beat reminder dispatch are still deferred — see [implementation-plan.md](implementation-plan.md) for validated/deferred detail.

## Model Set

```text
CourtEvent              -- hearings, trials, depositions, mediations, arbitrations
CourtPreparation        -- one per court event, tracks readiness
CourtPreparationItem    -- individual checklist item (document, evidence, witness, task)
Deadline
DeadlineReminder
DeadlineApproval
```

## Court Preparation View

Per matter/court event, the preparation view surfaces: court date, preparation percentage, required documents, missing documents, important evidence, witnesses, deadlines, open tasks, attorney notes, and AI preparation tools.

## Profession-Aware Checklists, Attorney Controls the Truth

Court-preparation checklist templates may eventually differ by professional type/practice area (for example criminal defense emphasizing evidence, witness statements, police reports, discovery, motions, and exhibits), sourced from the same `ProfessionalCapabilityProfile` extension point described in [professional-profile.md](professional-profile.md). The generated checklist is a starting recommendation, never presented as a legally exhaustive requirement list, and the attorney can always add, remove, or reorder items.

## Deadlines

`Deadline.source` is one of `MANUAL`, `COURT_ORDER`, `DOCUMENT_EXTRACTED`, `LEGAL_RULE_CALCULATED`, `AI_SUGGESTED`. An `AI_SUGGESTED` deadline is never silently promoted to an authoritative legal deadline — it requires explicit attorney confirmation (`DeadlineApproval`) before it drives reminders, dashboards, or the daily brief as a confirmed obligation.

## Reminders

Configurable reminder offsets (30/14/7/3/1 day, 2 hour) apply to court dates, deadlines, missing client documents, tasks, appointments, and incomplete court preparation. Celery and Celery Beat deliver reminders in Release 1; a dedicated notification/event-streaming platform is a later scaling concern, not a Release 1 requirement.

## Daily Lawyer Brief

The dashboard's daily brief aggregates today's court dates/meetings/deadlines/overdue tasks, urgent matters, court-preparation status, client messages/document requests, new/pending-review documents, and AI items awaiting attorney review. It is a read-optimized view over the models above, not a separate source of truth, and it is expected to become profession-aware over time via the same capability-profile mechanism used elsewhere.
