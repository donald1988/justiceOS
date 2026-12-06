"""Connecting a client's own JusticeOS account to a firm's client file.

A person can sign up as a client without any firm. Their portal shows a one-time connection
code (e.g. "K7QM-4XPD"). Giving it to a lawyer is the client's consent: the firm enters it, sees
the account's name to confirm it's the right person, and connects it. The code then changes, so
it can't be reused by anyone else, and the client is told which firm connected and can
disconnect at any time.

Client accounts are never listed or searchable by firms, and a wrong code reveals nothing.
"""

import re
import secrets

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.audit.services import record_audit_event
from apps.common.emails import send_email
from apps.organizations.models import OrganizationMembership

from .models import Client, ClientConnectCode, ClientPortalAccess
from .services import create_client, grant_portal_access

# No 0/O, 1/I/L: codes are read aloud and typed by hand.
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
INVALID_CODE = "This code doesn't match any client account. Ask the client for their current code."


def _new_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
    return f"{raw[:4]}-{raw[4:]}"


def normalize_code(value: str) -> str:
    """'k7qm 4xpd' / 'K7QM4XPD' -> 'K7QM-4XPD'; '' when it can't be a code."""
    raw = re.sub(r"[^A-Z0-9]", "", (value or "").upper())
    if len(raw) != CODE_LENGTH or any(char not in ALPHABET for char in raw):
        return ""
    return f"{raw[:4]}-{raw[4:]}"


def _assign_new_code(user) -> ClientConnectCode:
    for _attempt in range(5):
        try:
            with transaction.atomic():
                connect_code, _created = ClientConnectCode.objects.update_or_create(
                    user=user, defaults={"code": _new_code()}
                )
            return connect_code
        except IntegrityError:  # astronomically rare collision: try another code
            continue
    raise RuntimeError("Could not generate a unique connection code.")


def get_connect_code(user) -> ClientConnectCode:
    existing = ClientConnectCode.objects.filter(user=user).first()
    return existing or _assign_new_code(user)


def rotate_connect_code(user) -> ClientConnectCode:
    code = _assign_new_code(user)
    record_audit_event(
        action="client.connect_code_rotated",
        resource_type="user",
        resource_id=user.id,
        actor_id=user.id,
    )
    return code


def _account_for_code(code: str):
    normalized = normalize_code(code)
    if not normalized:
        return None
    row = (
        ClientConnectCode.objects.select_related("user")
        .filter(code=normalized, user__is_active=True)
        .first()
    )
    return row.user if row else None


def _check_can_connect(*, client: Client | None = None, user, organization_id=None) -> None:
    organization_id = organization_id or (client.organization_id if client else None)
    if OrganizationMembership.objects.filter(
        organization_id=organization_id, user=user, is_active=True
    ).exists():
        # A colleague's account as a "client" of their own firm would blur who sees what.
        raise ValidationError("This account belongs to a member of your organization.")


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[:2]}{'•' * max(len(local) - 2, 1)}@{domain}"


def preview_account(*, client: Client, code: str) -> dict:
    """Who the code belongs to, so the lawyer can confirm before connecting."""
    user = _account_for_code(code)
    if user is None:
        raise ValidationError(INVALID_CODE)
    _check_can_connect(client=client, user=user)
    name = f"{user.first_name} {user.last_name}".strip()
    return {
        "name": name or mask_email(user.email),
        "email": mask_email(user.email),
        "already_connected": ClientPortalAccess.objects.filter(
            client=client, user=user, is_active=True
        ).exists(),
    }


@transaction.atomic
def connect_client_account(*, client: Client, code: str, connected_by) -> ClientPortalAccess:
    user = _account_for_code(code)
    if user is None:
        raise ValidationError(INVALID_CODE)
    _check_can_connect(client=client, user=user)
    access = grant_portal_access(client=client, user=user, granted_by=connected_by)
    _assign_new_code(user)  # one-time: a code that has been used can't connect anyone else
    record_audit_event(
        action="client.account_connected",
        resource_type="client_portal_access",
        resource_id=access.id,
        organization_id=client.organization_id,
        actor_id=connected_by.id,
        metadata={"client_id": str(client.id), "method": "connect_code"},
    )
    from apps.notifications.services import notify_users

    firm = client.organization.name
    notify_users(
        user_ids=[user.id],
        organization_id=client.organization_id,
        kind="CLIENT_ACCOUNT_CONNECTED",
        params={"firm": firm},
        title=f"{firm} connected your account to their client file",
        link="/portal",
        resource_type="client_portal_access",
        resource_id=access.id,
    )
    transaction.on_commit(lambda: send_email(key="client.account_connected", user=user, firm=firm))
    return access


@transaction.atomic
def disconnect_client_account(*, access: ClientPortalAccess, disconnected_by) -> None:
    """Either side may end the connection; past messages and documents stay with the firm."""
    if not access.is_active:
        return
    access.is_active = False
    access.save(update_fields=["is_active"])
    record_audit_event(
        action="client.account_disconnected",
        resource_type="client_portal_access",
        resource_id=access.id,
        organization_id=access.organization_id,
        actor_id=disconnected_by.id,
        metadata={"by_client": disconnected_by.id == access.user_id},
    )


def _display_name(user) -> str:
    return f"{user.first_name} {user.last_name}".strip()


def _connected_client(*, organization, user) -> Client | None:
    return (
        Client.objects.filter(
            organization=organization, portal_accesses__user=user, portal_accesses__is_active=True
        )
        .distinct()
        .first()
    )


def preview_new_client(*, organization, code: str) -> dict:
    """Who the code belongs to before creating a client file from it, and whether this firm
    already has a client file connected to that account."""
    user = _account_for_code(code)
    if user is None:
        raise ValidationError(INVALID_CODE)
    _check_can_connect(user=user, organization_id=organization.id)
    existing = _connected_client(organization=organization, user=user)
    return {
        "name": _display_name(user) or mask_email(user.email),
        "email": mask_email(user.email),
        "existing_client": (
            {"id": str(existing.id), "display_name": existing.display_name} if existing else None
        ),
    }


@transaction.atomic
def add_client_from_code(*, organization, code: str, created_by) -> tuple[Client, bool]:
    """Creates a client file from the account the code belongs to (name, email, country and
    language from their profile) and connects it. Returns (client, created); when this firm is
    already connected to that account, the existing client file is returned instead."""
    user = _account_for_code(code)
    if user is None:
        raise ValidationError(INVALID_CODE)
    _check_can_connect(user=user, organization_id=organization.id)
    existing = _connected_client(organization=organization, user=user)
    if existing:
        return existing, False
    profile = getattr(user, "profile", None)
    client = create_client(
        organization=organization,
        created_by=created_by,
        display_name=_display_name(user) or user.email,
        # Sharing the code is the client's consent to this firm having their contact email.
        primary_email=user.email,
        country=(profile.country_id or "") if profile else "",
        preferred_language=(profile.language.code if profile and profile.language_id else ""),
    )
    connect_client_account(client=client, code=code, connected_by=created_by)
    return client, True
