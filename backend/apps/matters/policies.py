import uuid
from collections.abc import Iterable

from django.utils import timezone

from .models import (
    EthicalWallMembership,
    Matter,
    MatterAssignment,
    MatterPermission,
    TemporaryAccessGrant,
)


def is_walled_off(*, membership, matter: Matter) -> bool:
    return EthicalWallMembership.objects.filter(
        membership=membership, ethical_wall__matter=matter, ethical_wall__is_active=True
    ).exists()


def bulk_matter_access(
    *, membership, matter_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, bool]:
    """Same precedence as has_matter_access, batched to avoid N+1 queries when listing matters."""
    matter_ids = list(matter_ids)
    if membership is None or not matter_ids:
        return {}

    now = timezone.now()
    walled_ids = set(
        EthicalWallMembership.objects.filter(
            membership=membership,
            ethical_wall__matter_id__in=matter_ids,
            ethical_wall__is_active=True,
        ).values_list("ethical_wall__matter_id", flat=True)
    )
    permissions_by_matter = {
        permission.matter_id: permission
        for permission in MatterPermission.objects.filter(
            matter_id__in=matter_ids, membership=membership
        )
    }
    granted_ids = set(
        TemporaryAccessGrant.objects.filter(
            matter_id__in=matter_ids,
            membership=membership,
            revoked_at__isnull=True,
            expires_at__gt=now,
        ).values_list("matter_id", flat=True)
    )
    assigned_ids = set(
        MatterAssignment.objects.filter(
            matter_id__in=matter_ids, membership=membership, is_active=True
        ).values_list("matter_id", flat=True)
    )

    access: dict[uuid.UUID, bool] = {}
    for matter_id in matter_ids:
        if matter_id in walled_ids:
            access[matter_id] = False
            continue
        direct_permission = permissions_by_matter.get(matter_id)
        if direct_permission and (
            direct_permission.expires_at is None or direct_permission.expires_at > now
        ):
            access[matter_id] = direct_permission.effect == MatterPermission.Effect.ALLOW
            continue
        if matter_id in granted_ids:
            access[matter_id] = True
            continue
        access[matter_id] = matter_id in assigned_ids
    return access


def has_matter_access(*, membership, matter: Matter) -> bool:
    """Ethical wall denial always wins over deny/allow, temporary grants, and assignment."""
    return bulk_matter_access(membership=membership, matter_ids=[matter.id]).get(matter.id, False)
