"""Subscription revenue for platform staff: what JusticeOS earns, which firms pay, and which
owe money. Plan prices are in USD cents."""

from __future__ import annotations

from django.db.models import Count, Max, Min, Q, Sum
from django.utils import timezone

from apps.billing.models import OrganizationSubscription, SubscriptionCharge, SubscriptionPlan
from apps.billing.subscriptions import BILLABLE, is_paid, monthly_cents
from apps.organizations.models import OrganizationMembership

from .metrics import Window, by_value, in_previous, in_window, series

CURRENCY = "USD"


def _owners() -> dict:
    owners: dict = {}
    for org_id, email in OrganizationMembership.objects.filter(
        is_active=True, role__key="firm_owner"
    ).values_list("organization_id", "user__email"):
        owners.setdefault(org_id, []).append(email)
    return owners


def subscriptions_report(win: Window) -> dict:
    today = timezone.localdate()
    subscriptions = list(
        OrganizationSubscription.objects.select_related("plan", "organization").annotate(
            seats_used=Count(
                "organization__memberships",
                filter=Q(organization__memberships__is_active=True),
                distinct=True,
            )
        )
    )
    charges = SubscriptionCharge.objects.all()
    due = charges.filter(status=SubscriptionCharge.Status.DUE)
    overdue = due.filter(due_date__lt=today)
    paid = charges.filter(status=SubscriptionCharge.Status.PAID)
    per_org = {
        row["organization"]: row
        for row in charges.values("organization").annotate(
            owed=Sum("amount_cents", filter=Q(status="DUE")),
            overdue=Sum("amount_cents", filter=Q(status="DUE", due_date__lt=today)),
            oldest_due=Min("due_date", filter=Q(status="DUE")),
            last_paid=Max("paid_at", filter=Q(status="PAID")),
            paid_total=Sum("amount_cents", filter=Q(status="PAID")),
        )
    }
    owners = _owners()

    paying = [s for s in subscriptions if s.status in BILLABLE and is_paid(s.plan)]
    collected = int(in_window(paid, "paid_at", win).aggregate(t=Sum("amount_cents"))["t"] or 0)
    collected_before = int(
        in_previous(paid, "paid_at", win).aggregate(t=Sum("amount_cents"))["t"] or 0
    )
    canceled = OrganizationSubscription.objects.filter(status="CANCELED")

    firms = []
    for sub in subscriptions:
        ledger = per_org.get(sub.organization_id, {})
        firms.append(
            {
                "organization_id": str(sub.organization_id),
                "name": sub.organization.name,
                "country": sub.organization.country_id,
                "plan_code": sub.plan.code,
                "plan_name": sub.plan.name,
                "price_cents": sub.plan.price_cents,
                "interval": sub.plan.billing_interval,
                "status": sub.status,
                "seats_used": sub.seats_used,
                "seat_limit": sub.plan.seat_limit,
                "over_seat_limit": sub.plan.seat_limit is not None
                and sub.seats_used > sub.plan.seat_limit,
                "current_period_end": sub.current_period_end,
                "owed_cents": int(ledger.get("owed") or 0),
                "overdue_cents": int(ledger.get("overdue") or 0),
                "oldest_due": ledger.get("oldest_due"),
                "days_overdue": (today - ledger["oldest_due"]).days
                if ledger.get("oldest_due") and ledger["oldest_due"] < today
                else 0,
                "last_paid_at": ledger.get("last_paid"),
                "paid_total_cents": int(ledger.get("paid_total") or 0),
                "owners": owners.get(sub.organization_id, []),
                "since": sub.created_at,
            }
        )
    firms.sort(
        key=lambda f: (-f["overdue_cents"], -f["owed_cents"], -f["price_cents"], f["name"].lower())
    )

    return {
        "period": win.as_dict(),
        "currency": CURRENCY,
        "kpis": {
            "mrr": {"value": sum(monthly_cents(s.plan) for s in paying)},
            "paying_firms": {"value": len(paying)},
            "free_firms": {
                "value": sum(
                    1 for s in subscriptions if s.status in BILLABLE and not is_paid(s.plan)
                )
            },
            "past_due_firms": {
                "value": sum(
                    1 for s in subscriptions if s.status == OrganizationSubscription.Status.PAST_DUE
                )
            },
            "owed": {"value": int(due.aggregate(t=Sum("amount_cents"))["t"] or 0)},
            "overdue": {"value": int(overdue.aggregate(t=Sum("amount_cents"))["t"] or 0)},
            "collected": {"value": collected, "previous": collected_before},
            "canceled": {
                "value": in_window(canceled, "canceled_at", win).count(),
                "previous": in_previous(canceled, "canceled_at", win).count(),
            },
            "over_seat_limit": {"value": sum(1 for f in firms if f["over_seat_limit"])},
        },
        "charts": {
            "collected": [
                {"date": day, "collected": value}
                for day, value in series(paid, "paid_at", win, total="amount_cents").items()
            ],
            "plans": [
                {"key": s["plan__name"], "count": s["n"]}
                for s in OrganizationSubscription.objects.values("plan__name")
                .annotate(n=Count("pk"))
                .order_by("-n")
            ],
            "statuses": by_value(OrganizationSubscription.objects.all(), "status"),
        },
        "plans": [
            {
                "code": plan.code,
                "name": plan.name,
                "price_cents": plan.price_cents,
                "interval": plan.billing_interval,
            }
            for plan in SubscriptionPlan.objects.filter(is_active=True)
        ],
        "firms": firms,
        "due_charges": [
            {
                "id": str(charge.id),
                "organization_id": str(charge.organization_id),
                "organization": charge.organization.name,
                "plan": charge.plan.name,
                "amount_cents": charge.amount_cents,
                "period_start": charge.period_start,
                "period_end": charge.period_end,
                "due_date": charge.due_date,
                "overdue": charge.due_date < today,
            }
            for charge in due.select_related("organization", "plan").order_by("due_date")[:300]
        ],
    }
