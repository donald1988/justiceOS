"""Subscription billing: what each firm owes JusticeOS, and who is behind.

Every period of a paid plan opens one SubscriptionCharge, due GRACE_DAYS after the period
starts. A charge still DUE after its due date turns the subscription PAST_DUE; paying (or a
platform administrator waiving) every overdue charge brings it back to ACTIVE.

No card processor is wired yet, so payments are recorded by a platform administrator (bank
transfer, mobile money, cash...). A real provider would call `mark_paid` from its webhook.
`run_subscription_billing` runs daily (Celery beat) to open renewals and update statuses.
"""

from __future__ import annotations

import calendar
from datetime import datetime, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_audit_event

from .models import OrganizationSubscription, SubscriptionCharge, SubscriptionPlan

GRACE_DAYS = getattr(settings, "SUBSCRIPTION_GRACE_DAYS", 7)
BILLABLE = (
    OrganizationSubscription.Status.ACTIVE,
    OrganizationSubscription.Status.PAST_DUE,
    OrganizationSubscription.Status.TRIALING,
)


def is_paid(plan: SubscriptionPlan) -> bool:
    return plan.price_cents > 0


def monthly_cents(plan: SubscriptionPlan) -> int:
    """Price per month, for MRR: a yearly plan counts a twelfth of its price each month."""
    if plan.billing_interval == SubscriptionPlan.BillingInterval.YEAR:
        return round(plan.price_cents / 12)
    return plan.price_cents


def add_interval(start: datetime, plan: SubscriptionPlan) -> datetime:
    months = 12 if plan.billing_interval == SubscriptionPlan.BillingInterval.YEAR else 1
    month_index = start.month - 1 + months
    year, month = start.year + month_index // 12, month_index % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])  # 31 Jan + 1 month = 28/29 Feb
    return start.replace(year=year, month=month, day=day)


def open_period(
    subscription: OrganizationSubscription, start: datetime
) -> SubscriptionCharge | None:
    """Bills the period starting at `start` (once) and moves the subscription's period end."""
    plan = subscription.plan
    if not is_paid(plan):
        return None
    end = add_interval(start, plan)
    charge, _ = SubscriptionCharge.objects.get_or_create(
        organization_id=subscription.organization_id,
        period_start=start,
        defaults={
            "plan": plan,
            "period_end": end,
            "amount_cents": plan.price_cents,
            "due_date": (start + timedelta(days=GRACE_DAYS)).date(),
        },
    )
    subscription.current_period_end = end
    subscription.save(update_fields=["current_period_end", "updated_at"])
    return charge


def overdue_charges(organization_id):
    return SubscriptionCharge.objects.filter(
        organization_id=organization_id,
        status=SubscriptionCharge.Status.DUE,
        due_date__lt=timezone.localdate(),
    )


def refresh_status(subscription: OrganizationSubscription) -> str:
    if subscription.status not in BILLABLE:
        return subscription.status
    behind = overdue_charges(subscription.organization_id).exists()
    wanted = (
        OrganizationSubscription.Status.PAST_DUE
        if behind
        else OrganizationSubscription.Status.ACTIVE
        if subscription.status == OrganizationSubscription.Status.PAST_DUE
        else subscription.status
    )
    if wanted != subscription.status:
        before = subscription.status
        subscription.status = wanted
        subscription.save(update_fields=["status", "updated_at"])
        record_audit_event(
            action="billing.subscription_status_changed",
            resource_type="organization_subscription",
            resource_id=subscription.id,
            organization_id=subscription.organization_id,
            metadata={"before": before, "after": wanted},
        )
    return wanted


def run_subscription_billing(now: datetime | None = None) -> dict:
    now = now or timezone.now()
    opened = changed = 0
    subscriptions = OrganizationSubscription.objects.select_related("plan").filter(
        status__in=BILLABLE, plan__price_cents__gt=0
    )
    for subscription in subscriptions:
        with transaction.atomic():
            if subscription.current_period_end is None:
                opened += bool(open_period(subscription, now))
            # Catch up at most a year of missed renewals (the task normally runs daily).
            for _ in range(12):
                period_end = subscription.current_period_end
                if period_end is None or period_end > now:
                    break
                opened += bool(open_period(subscription, period_end))
            before = subscription.status
            changed += refresh_status(subscription) != before
    return {"charges_opened": opened, "statuses_changed": changed}


def _charge_for_admin(actor, charge_id) -> SubscriptionCharge:
    from apps.staff.services import require_platform_admin

    require_platform_admin(actor)
    charge = (
        SubscriptionCharge.objects.select_for_update()
        .select_related("organization")
        .filter(id=charge_id)
        .first()
    )
    if charge is None:
        raise ValidationError("Charge not found.")
    if charge.status != SubscriptionCharge.Status.DUE:
        raise ValidationError("This charge is already settled.")
    return charge


def _settled(charge: SubscriptionCharge, actor, action: str) -> SubscriptionCharge:
    subscription = OrganizationSubscription.objects.filter(
        organization_id=charge.organization_id
    ).first()
    if subscription is not None:
        refresh_status(subscription)
    record_audit_event(
        action=action,
        resource_type="subscription_charge",
        resource_id=charge.id,
        organization_id=charge.organization_id,
        actor_id=getattr(actor, "id", None),
        sensitivity="CONFIDENTIAL",
        metadata={
            "amount_cents": charge.amount_cents,
            "currency": charge.currency_code,
            "method": charge.method,
            "reference": charge.reference,
            "period_start": charge.period_start.isoformat(),
        },
    )
    return charge


@transaction.atomic
def mark_paid(
    *, actor, charge_id, method: str, reference: str = "", note: str = "", paid_at=None
) -> SubscriptionCharge:
    charge = _charge_for_admin(actor, charge_id)
    if method not in SubscriptionCharge.Method.values:
        raise ValidationError("Choose how the firm paid.")
    charge.status = SubscriptionCharge.Status.PAID
    charge.method = method
    charge.reference = reference.strip()[:128]
    charge.note = note.strip()[:500]
    charge.paid_at = paid_at or timezone.now()
    charge.recorded_by = actor
    charge.save()
    return _settled(charge, actor, "billing.subscription_payment_recorded")


@transaction.atomic
def waive(*, actor, charge_id, note: str) -> SubscriptionCharge:
    if not note.strip():
        raise ValidationError("Say why this charge is waived; it goes in the audit trail.")
    charge = _charge_for_admin(actor, charge_id)
    charge.status = SubscriptionCharge.Status.WAIVED
    charge.note = note.strip()[:500]
    charge.recorded_by = actor
    charge.save()
    return _settled(charge, actor, "billing.subscription_charge_waived")
