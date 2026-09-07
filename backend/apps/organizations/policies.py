from django.utils import timezone

from .models import OrganizationMembership, UserPermission


def has_permission(*, membership: OrganizationMembership, permission_code: str) -> bool:
    direct_permission = (
        membership.direct_permissions.select_related("permission")
        .filter(permission__code=permission_code, expires_at__isnull=True)
        .union(
            membership.direct_permissions.select_related("permission").filter(
                permission__code=permission_code, expires_at__gt=timezone.now()
            )
        )
        .order_by("effect")
        .first()
    )
    if direct_permission and direct_permission.effect == UserPermission.Effect.DENY:
        return False
    if direct_permission:
        return direct_permission.effect == UserPermission.Effect.ALLOW
    return membership.role.role_permissions.filter(permission__code=permission_code).exists()
