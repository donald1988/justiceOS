"""Adding people to the JusticeOS team and changing their platform roles.

Only a platform administrator (superuser) can do any of this, and only from an account with
two-factor authentication when PLATFORM_ADMIN_REQUIRE_MFA is on (always in production). Nobody
can change their own roles, and the platform always keeps at least one administrator. Every
change is written to the audit trail and the person is told by email.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import PasswordResetToken, UserProfile, UserSession
from apps.audit.services import record_audit_event
from apps.common.emails import frontend_link, send_email
from apps.organizations.firm_admin import user_has_mfa

from .roles import ROLE_GROUPS, ROLES, is_platform_admin, roles_of

ALL_ROLES = ("superuser", *ROLES)


def require_platform_admin(actor) -> None:
    if not is_platform_admin(actor):
        raise PermissionError("Only a JusticeOS platform administrator can manage the team.")
    if getattr(settings, "PLATFORM_ADMIN_REQUIRE_MFA", True) and not user_has_mfa(actor):
        raise PermissionError("Turn on two-factor authentication before managing the team.")


def _clean_roles(roles) -> set[str]:
    chosen = set(roles or [])
    unknown = chosen - set(ALL_ROLES)
    if unknown:
        raise ValidationError(f"Unknown role(s): {', '.join(sorted(unknown))}.")
    return chosen


def _admin_count() -> int:
    return get_user_model().objects.filter(is_superuser=True, is_active=True).count()


def set_roles(user, roles: set[str]) -> None:
    """Writes roles with no checks or audit: for seed data and tests only. Use the functions
    below for real changes."""
    user.is_superuser = "superuser" in roles
    user.is_staff = bool(roles)
    user.save(update_fields=["is_superuser", "is_staff", "updated_at"])
    groups = {role: Group.objects.get_or_create(name=name)[0] for role, name in ROLE_GROUPS.items()}
    for role, group in groups.items():
        if role in roles:
            user.groups.add(group)
        else:
            user.groups.remove(group)


def team():
    users = (
        get_user_model()
        .objects.filter(is_active=True)
        .filter(is_staff=True)
        .order_by("-is_superuser", "first_name", "last_name", "email")
    )
    return [
        {
            "id": str(user.id),
            "email": user.email,
            "name": f"{user.first_name} {user.last_name}".strip() or user.email,
            "roles": roles_of(user),
            "has_mfa": user_has_mfa(user),
            "last_login": user.last_login,
            "created_at": user.created_at,
        }
        for user in users.prefetch_related("groups").select_related("mfa_configuration")
    ]


@transaction.atomic
def add_member(*, actor, email: str, first_name: str, last_name: str, roles) -> object:
    """Gives platform roles to an account, creating it (with a set-password link) if needed."""
    require_platform_admin(actor)
    chosen = _clean_roles(roles)
    if not chosen:
        raise ValidationError("Choose at least one role.")
    email = email.strip().lower()
    validate_email(email)
    User = get_user_model()
    existing = User.objects.filter(email__iexact=email).first()
    created = existing is None
    if existing is not None:
        if existing.is_staff:
            raise ValidationError("This person is already on the team. Change their roles instead.")
        user = existing
    else:
        user = User.objects.create_user(
            email,
            secrets.token_urlsafe(24),
            first_name=first_name.strip(),
            last_name=last_name.strip(),
        )
        user.is_email_verified = True
        user.save(update_fields=["is_email_verified"])
        UserProfile.objects.get_or_create(
            user=user, defaults={"display_name": f"{first_name} {last_name}".strip()}
        )
    set_roles(user, chosen)
    record_audit_event(
        action="platform.staff_added",
        resource_type="user",
        resource_id=user.id,
        actor_id=actor.id,
        sensitivity="CONFIDENTIAL",
        metadata={"roles": sorted(chosen), "new_account": created},
    )
    if created:
        raw_token = secrets.token_urlsafe(32)
        PasswordResetToken.objects.create(
            user=user,
            token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
            expires_at=timezone.now() + timedelta(hours=72),
        )
        link = frontend_link("/set-password", token=raw_token, welcome="1")
    else:
        link = frontend_link("/login")
    transaction.on_commit(
        lambda: send_email(
            key="platform.staff_added",
            user=user,
            inviter=actor.email,
            roles=", ".join(sorted(chosen)),
            link=link,
        )
    )
    return user


def _target(actor, user_id):
    if str(actor.id) == str(user_id):
        raise ValidationError(
            "You can't change your own platform roles. Ask another administrator."
        )
    user = get_user_model().objects.filter(id=user_id, is_active=True).first()
    if user is None:
        raise ValidationError("Team member not found.")
    return user


@transaction.atomic
def change_roles(*, actor, user_id, roles) -> object:
    require_platform_admin(actor)
    user = _target(actor, user_id)
    chosen = _clean_roles(roles)
    if not chosen:
        raise ValidationError("Choose at least one role, or remove the person from the team.")
    before = set(roles_of(user))
    if user.is_superuser and "superuser" not in chosen and _admin_count() <= 1:
        raise ValidationError("JusticeOS needs at least one platform administrator.")
    set_roles(user, chosen)
    record_audit_event(
        action="platform.staff_roles_changed",
        resource_type="user",
        resource_id=user.id,
        actor_id=actor.id,
        sensitivity="CONFIDENTIAL",
        metadata={"before": sorted(before), "after": sorted(chosen)},
    )
    transaction.on_commit(
        lambda: send_email(
            key="platform.staff_roles_changed",
            user=user,
            roles=", ".join(sorted(chosen)),
            link=frontend_link("/login"),
        )
    )
    return user


@transaction.atomic
def remove_member(*, actor, user_id) -> None:
    """Takes away every platform role and signs the person out everywhere. Their own account
    (and any firm membership they have) stays."""
    require_platform_admin(actor)
    user = _target(actor, user_id)
    if user.is_superuser and _admin_count() <= 1:
        raise ValidationError("JusticeOS needs at least one platform administrator.")
    before = roles_of(user)
    set_roles(user, set())
    UserSession.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=timezone.now())
    record_audit_event(
        action="platform.staff_removed",
        resource_type="user",
        resource_id=user.id,
        actor_id=actor.id,
        sensitivity="CONFIDENTIAL",
        metadata={"before": before},
    )
