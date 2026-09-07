"""Court preparation & deadline models per docs/court-preparation.md."""

import uuid

from django.conf import settings
from django.db import models

from apps.common.tenancy import TenantQuerySet
from apps.matters.models import Matter
from apps.organizations.models import Organization


class CourtEvent(models.Model):
    class EventType(models.TextChoices):
        HEARING = "HEARING", "Hearing"
        TRIAL = "TRIAL", "Trial"
        DEPOSITION = "DEPOSITION", "Deposition"
        MEDIATION = "MEDIATION", "Mediation"
        ARBITRATION = "ARBITRATION", "Arbitration"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"
        POSTPONED = "POSTPONED", "Postponed"
        ARCHIVED = "ARCHIVED", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="court_events"
    )
    matter = models.ForeignKey(Matter, on_delete=models.CASCADE, related_name="court_events")
    event_type = models.CharField(
        max_length=16, choices=EventType.choices, default=EventType.HEARING
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SCHEDULED)
    scheduled_at = models.DateTimeField()
    location = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        indexes = [
            models.Index(fields=["organization", "matter"]),
            models.Index(fields=["organization", "scheduled_at"]),
        ]
        ordering = ["scheduled_at"]

    def __str__(self) -> str:
        return f"{self.get_event_type_display()} — {self.matter_id}"


class CourtPreparation(models.Model):
    """One per court event; readiness is derived from its checklist items, never stored."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    court_event = models.OneToOneField(
        CourtEvent, on_delete=models.CASCADE, related_name="preparation"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def readiness_percentage(self) -> int:
        items = list(self.items.all())
        if not items:
            return 0
        complete = sum(1 for item in items if item.is_complete)
        return round((complete / len(items)) * 100)


class CourtPreparationItem(models.Model):
    class ItemType(models.TextChoices):
        DOCUMENT = "DOCUMENT", "Document"
        EVIDENCE = "EVIDENCE", "Evidence"
        WITNESS = "WITNESS", "Witness"
        TASK = "TASK", "Task"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    preparation = models.ForeignKey(
        CourtPreparation, on_delete=models.CASCADE, related_name="items"
    )
    item_type = models.CharField(max_length=16, choices=ItemType.choices, default=ItemType.TASK)
    description = models.CharField(max_length=500)
    document = models.ForeignKey(
        "documents.Document", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    is_complete = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]


class Deadline(models.Model):
    """`AI_SUGGESTED` deadlines require a `DeadlineApproval` before `is_confirmed` becomes true."""

    class Source(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        COURT_ORDER = "COURT_ORDER", "Court order"
        DOCUMENT_EXTRACTED = "DOCUMENT_EXTRACTED", "Document extracted"
        LEGAL_RULE_CALCULATED = "LEGAL_RULE_CALCULATED", "Legal rule calculated"
        AI_SUGGESTED = "AI_SUGGESTED", "AI suggested"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="deadlines"
    )
    matter = models.ForeignKey(Matter, on_delete=models.CASCADE, related_name="deadlines")
    court_event = models.ForeignKey(
        CourtEvent, on_delete=models.SET_NULL, null=True, blank=True, related_name="deadlines"
    )
    title = models.CharField(max_length=255)
    due_at = models.DateTimeField()
    source = models.CharField(max_length=32, choices=Source.choices, default=Source.MANUAL)
    is_confirmed = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        indexes = [
            models.Index(fields=["organization", "matter"]),
            models.Index(fields=["organization", "due_at"]),
        ]
        ordering = ["due_at"]


class DeadlineReminder(models.Model):
    class Offset(models.TextChoices):
        DAYS_30 = "DAYS_30", "30 days"
        DAYS_14 = "DAYS_14", "14 days"
        DAYS_7 = "DAYS_7", "7 days"
        DAYS_3 = "DAYS_3", "3 days"
        DAYS_1 = "DAYS_1", "1 day"
        HOURS_2 = "HOURS_2", "2 hours"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    deadline = models.ForeignKey(Deadline, on_delete=models.CASCADE, related_name="reminders")
    offset = models.CharField(max_length=16, choices=Offset.choices)
    scheduled_for = models.DateTimeField()
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["deadline", "offset"], name="unique_deadline_reminder_offset"
            )
        ]
        ordering = ["scheduled_for"]


class DeadlineApproval(models.Model):
    """Immutable; this is the only mechanism that confirms an AI-suggested deadline."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    deadline = models.OneToOneField(Deadline, on_delete=models.PROTECT, related_name="approval")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    notes = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs) -> None:
        if not self._state.adding:
            raise RuntimeError("Deadline approvals are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Deadline approvals cannot be deleted.")
