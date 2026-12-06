import hashlib
import secrets
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_audit_event
from apps.common.services import record_outbox_event
from apps.jurisdictions.services import get_country, get_language
from apps.organizations.models import Organization

from .models import Client, ClientPortalAccess, ClientPortalInvitation


@transaction.atomic
def create_client(
    *,
    organization: Organization,
    created_by,
    display_name: str,
    primary_email: str = "",
    primary_phone: str = "",
    country: str = "",
    preferred_language: str = "",
) -> Client:
    """Country/language default to the firm's: most clients share the firm's country, and
    communications should go out in a language the firm actually works in."""
    client = Client.objects.create(
        organization=organization,
        created_by=created_by,
        display_name=display_name,
        primary_email=primary_email,
        primary_phone=primary_phone,
        country=get_country(country) if country else organization.country,
        preferred_language=get_language(preferred_language) or organization.default_language,
    )
    record_audit_event(
        action="client.created",
        resource_type="client",
        resource_id=client.id,
        organization_id=organization.id,
        actor_id=created_by.id,
    )
    record_outbox_event(
        event_type="client.created",
        resource_type="client",
        resource_id=client.id,
        organization_id=organization.id,
        actor_id=created_by.id,
        payload={"client_id": str(client.id)},
    )
    return client


@transaction.atomic
def invite_client_portal_access(*, client: Client, invited_by, email: str) -> str:
    raw_token = secrets.token_urlsafe(32)
    invitation = ClientPortalInvitation.objects.create(
        organization=client.organization,
        client=client,
        email=email.lower(),
        invited_by=invited_by,
        token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
        expires_at=timezone.now() + timedelta(days=7),
    )
    record_audit_event(
        action="client.portal_invitation_created",
        resource_type="client_portal_invitation",
        resource_id=invitation.id,
        organization_id=client.organization_id,
        actor_id=invited_by.id,
    )
    record_outbox_event(
        event_type="client.portal_invitation_created",
        resource_type="client_portal_invitation",
        resource_id=invitation.id,
        organization_id=client.organization_id,
        actor_id=invited_by.id,
        payload={"email": invitation.email},
    )
    return raw_token


@transaction.atomic
def grant_portal_access(*, client: Client, user, granted_by) -> ClientPortalAccess:
    access, _ = ClientPortalAccess.objects.update_or_create(
        client=client,
        user=user,
        defaults={
            "organization": client.organization,
            "is_active": True,
            "accepted_at": timezone.now(),
        },
    )
    record_audit_event(
        action="client.portal_access_granted",
        resource_type="client_portal_access",
        resource_id=access.id,
        organization_id=client.organization_id,
        actor_id=granted_by.id,
    )
    return access


@transaction.atomic
def accept_client_portal_invitation(*, user, token: str) -> ClientPortalAccess:
    from apps.accounts.services import require_verified_email

    require_verified_email(user)
    invitation = (
        ClientPortalInvitation.objects.select_for_update()
        .select_related("client", "organization")
        .filter(
            token_hash=hashlib.sha256(token.encode()).hexdigest(),
            accepted_at__isnull=True,
            expires_at__gt=timezone.now(),
        )
        .first()
    )
    if invitation is None or invitation.email.lower() != user.email.lower():
        raise ValidationError("Invitation is invalid, expired, or not addressed to this user.")
    access = grant_portal_access(client=invitation.client, user=user, granted_by=user)
    invitation.accepted_at = timezone.now()
    invitation.save(update_fields=["accepted_at"])
    return access
