from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_audit_event
from apps.common.services import record_outbox_event
from apps.organizations.models import Organization, OrganizationInvitation, OrganizationMembership

from .models import OrganizationSubscription, SubscriptionPlan
from .providers import get_payment_provider

DEFAULT_PLAN_CODE = "FREE"


def start_default_subscription(*, organization: Organization) -> OrganizationSubscription:
    """Every organization gets a FREE subscription at creation time; never left unsubscribed."""
    plan = SubscriptionPlan.objects.get(code=DEFAULT_PLAN_CODE)
    subscription, _ = OrganizationSubscription.objects.get_or_create(
        organization=organization,
        defaults={"plan": plan, "status": OrganizationSubscription.Status.ACTIVE},
    )
    return subscription


def current_subscription(*, organization: Organization) -> OrganizationSubscription:
    subscription = (
        OrganizationSubscription.objects.select_related("plan")
        .filter(organization=organization)
        .first()
    )
    if subscription is not None:
        return subscription
    return start_default_subscription(organization=organization)


def seat_usage(*, organization: Organization) -> int:
    return OrganizationMembership.objects.filter(organization=organization, is_active=True).count()


def _seats_consumed(*, organization: Organization) -> int:
    """Active members plus pending invitations, so over-inviting can't bypass the seat limit."""
    pending_invitations = OrganizationInvitation.objects.filter(
        organization=organization, accepted_at__isnull=True, expires_at__gt=timezone.now()
    ).count()
    return seat_usage(organization=organization) + pending_invitations


def enforce_seat_limit(*, organization: Organization) -> None:
    """Called before inviting a new member; blocks growth past the active plan's seat limit."""
    subscription = current_subscription(organization=organization)
    seat_limit = subscription.plan.seat_limit
    if seat_limit is None:
        return
    if _seats_consumed(organization=organization) >= seat_limit:
        raise ValidationError(
            "Seat limit reached for the current plan. Upgrade the organization's plan to invite "
            "more members."
        )


@transaction.atomic
def subscribe_organization(
    *, organization: Organization, plan_code: str, actor
) -> OrganizationSubscription:
    plan = SubscriptionPlan.objects.filter(code=plan_code, is_active=True).first()
    if plan is None:
        raise ValidationError("Unknown or inactive plan.")
    if plan.seat_limit is not None and seat_usage(organization=organization) > plan.seat_limit:
        raise ValidationError(
            "This organization has more active members than the selected plan allows."
        )
    result = get_payment_provider().start_subscription(organization_id=organization.id, plan=plan)
    subscription, _ = OrganizationSubscription.objects.update_or_create(
        organization=organization,
        defaults={
            "plan": plan,
            "status": OrganizationSubscription.Status.ACTIVE,
            "current_period_end": timezone.now() + timedelta(days=30),
            "canceled_at": None,
            "external_subscription_id": result.external_subscription_id,
        },
    )
    # Paid plans are billed from today; the first charge is due after the grace period.
    from .subscriptions import open_period

    open_period(subscription, timezone.now())
    record_audit_event(
        action="billing.subscription_changed",
        resource_type="organization_subscription",
        resource_id=subscription.id,
        organization_id=organization.id,
        actor_id=actor.id,
        metadata={"plan_code": plan.code},
    )
    record_outbox_event(
        event_type="billing.subscription_changed",
        resource_type="organization_subscription",
        resource_id=subscription.id,
        organization_id=organization.id,
        actor_id=actor.id,
        payload={"plan_code": plan.code},
    )
    return subscription


@transaction.atomic
def cancel_subscription(*, organization: Organization, actor) -> OrganizationSubscription:
    """Cancels immediately and reverts to the FREE plan; no proration/grace-period handling yet."""
    subscription = current_subscription(organization=organization)
    if subscription.external_subscription_id:
        get_payment_provider().cancel_subscription(
            external_subscription_id=subscription.external_subscription_id
        )
    free_plan = SubscriptionPlan.objects.get(code=DEFAULT_PLAN_CODE)
    subscription.plan = free_plan
    subscription.status = OrganizationSubscription.Status.CANCELED
    subscription.canceled_at = timezone.now()
    subscription.current_period_end = None
    subscription.external_subscription_id = ""
    subscription.save(
        update_fields=[
            "plan",
            "status",
            "canceled_at",
            "current_period_end",
            "external_subscription_id",
            "updated_at",
        ]
    )
    record_audit_event(
        action="billing.subscription_canceled",
        resource_type="organization_subscription",
        resource_id=subscription.id,
        organization_id=organization.id,
        actor_id=actor.id,
    )
    record_outbox_event(
        event_type="billing.subscription_canceled",
        resource_type="organization_subscription",
        resource_id=subscription.id,
        organization_id=organization.id,
        actor_id=actor.id,
        payload={},
    )
    return subscription
