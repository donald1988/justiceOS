"""Creating and reading in-app notifications.

Every helper resolves recipients from server-side relationships (memberships, portal access,
matter walls) — callers never pass arbitrary user lists from request data. Creation happens on
transaction commit, so a rolled-back action never leaves a notice behind.
"""

from collections.abc import Iterable

from django.db import transaction
from django.utils import timezone

from apps.clients.models import ClientPortalAccess
from apps.matters.models import EthicalWallMembership
from apps.organizations.models import OrganizationMembership
from apps.organizations.policies import has_permission

from .models import Notification


def _safe_link(link: str) -> str:
    """In-app paths only ("/billing"), so a notice can never send a user off-site."""
    link = (link or "").strip()
    if not link.startswith("/") or link.startswith("//") or "\\" in link:
        return ""
    return link[:255]


def _create(*, user_ids: Iterable, organization_id, kind: str, title: str, body: str = "",
            params: dict | None = None, link: str = "", resource_type: str = "",
            resource_id=None) -> None:  # fmt: skip
    unique_ids = list(dict.fromkeys(uid for uid in user_ids if uid))
    if not unique_ids:
        return
    rows = [
        Notification(
            recipient_id=user_id,
            organization_id=organization_id,
            kind=kind,
            params=params or {},
            title=title[:255],
            body=body[:500],
            link=_safe_link(link),
            resource_type=resource_type,
            resource_id=resource_id,
        )
        for user_id in unique_ids
    ]
    transaction.on_commit(lambda: Notification.objects.bulk_create(rows))


def notify_users(*, user_ids: Iterable, organization_id=None, **notice) -> None:
    _create(user_ids=user_ids, organization_id=organization_id, **notice)


def notify_client_portal_users(*, client_id, **notice) -> None:
    accesses = ClientPortalAccess.objects.filter(client_id=client_id, is_active=True)
    first = accesses.first()
    _create(
        user_ids=accesses.values_list("user_id", flat=True),
        organization_id=first.organization_id if first else None,
        **notice,
    )


def notify_organization(
    *, organization_id, permission_code: str, exclude_matter_id=None, **notice
) -> None:
    """Every active member holding `permission_code`, minus anyone walled off from the matter."""
    memberships = OrganizationMembership.objects.filter(
        organization_id=organization_id, is_active=True
    ).select_related("role")
    walled = set()
    if exclude_matter_id:
        walled = set(
            EthicalWallMembership.objects.filter(
                ethical_wall__matter_id=exclude_matter_id, ethical_wall__is_active=True
            ).values_list("membership_id", flat=True)
        )
    user_ids = [
        membership.user_id
        for membership in memberships
        if membership.id not in walled
        and has_permission(membership=membership, permission_code=permission_code)
    ]
    _create(user_ids=user_ids, organization_id=organization_id, **notice)


# --- reading ----------------------------------------------------------------------------------


def notifications_for(user):
    return Notification.objects.filter(recipient=user)


def unread_count(user) -> int:
    return Notification.objects.filter(recipient=user, read_at__isnull=True).count()


def mark_read(*, user, notification_ids: list | None = None) -> int:
    """Marks the user's own notifications read (all unread ones when no ids are given)."""
    queryset = Notification.objects.filter(recipient=user, read_at__isnull=True)
    if notification_ids is not None:
        queryset = queryset.filter(id__in=notification_ids)
    return queryset.update(read_at=timezone.now())
