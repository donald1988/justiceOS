"""Platform roles: what a JusticeOS employee may do across every firm.

    superuser              everything, and the only role that can add staff or change roles
    verification_reviewer  decides lawyer identity, licence and firm checks (/staff/verification)
    platform_auditor       reads platform-wide reports and the audit trail (/staff/insights)

Roles are Django groups, so they also show in the Django admin. `is_staff` is kept in step with
them: true exactly when someone holds at least one role. Firm roles (owner, admin, attorney...)
are a separate system, managed inside each firm by that firm's owners and admins.
"""

from __future__ import annotations

ROLE_GROUPS = {
    "verification_reviewer": "Platform: verification reviewers",
    "platform_auditor": "Platform: auditors",
}
ROLES = tuple(ROLE_GROUPS)


def _active(user) -> bool:
    return bool(user and user.is_authenticated and user.is_active)


def roles_of(user) -> list[str]:
    if not _active(user):
        return []
    if user.is_superuser:
        return ["superuser", *ROLES]
    names = set(user.groups.values_list("name", flat=True))
    return [role for role, group in ROLE_GROUPS.items() if group in names]


def has_role(user, role: str) -> bool:
    if not _active(user):
        return False
    if user.is_superuser:
        return True
    return user.groups.filter(name=ROLE_GROUPS[role]).exists()


def can_review_verifications(user) -> bool:
    return has_role(user, "verification_reviewer")


def can_view_platform_insights(user) -> bool:
    return has_role(user, "platform_auditor")


def is_platform_admin(user) -> bool:
    return _active(user) and bool(user.is_superuser)
