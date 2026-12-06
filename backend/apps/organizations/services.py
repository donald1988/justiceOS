import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.audit.services import record_audit_event
from apps.common.emails import frontend_link, send_email
from apps.common.services import record_outbox_event
from apps.jurisdictions.services import (
    FALLBACK_COUNTRY,
    default_ui_language,
    ensure_workspaces_allowed,
    get_country,
    get_language,
    get_languages,
)

from .models import (
    Organization,
    OrganizationInvitation,
    OrganizationMembership,
    Permission,
    Role,
    RolePermission,
    UserPermission,
)

ATTORNEY_PERMISSIONS = {
    "client.view": "View organization clients.",
    "client.create": "Create organization clients.",
    "client.portal_invite": "Invite clients to the client portal.",
    "matter.create": "Create matters.",
    "document.upload": "Upload documents to matters.",
    "document.share": "Share documents with clients.",
    "ai.query": "Ask AI questions about matter content.",
    "court_prep.manage": "Manage court events, preparation checklists, and deadlines.",
    "billing.invoice_view": "View client invoices and payments.",
    "billing.invoice_manage": "Create, issue and void client invoices and record payments.",
    "contract.manage": "Create contracts and templates and send them for e-signature.",
}

FIRM_OWNER_PERMISSIONS = {
    "organization.manage": "Manage organization settings.",
    "organization.security_manage": "Manage organization security settings.",
    "organization.billing_manage": "Manage the organization's subscription and billing plan.",
    "user.invite": "Invite organization staff.",
    "user.role_assign": "Assign organization roles.",
    "audit.view": "View organization audit events.",
    "client.view": "View organization clients.",
    "client.create": "Create organization clients.",
    "client.portal_invite": "Invite clients to the client portal.",
    "professional.manage": "Manage other members' professional profiles.",
    "matter.create": "Create matters.",
    "matter.permission_manage": "Manage matter assignments and matter-level permissions.",
    "matter.ethical_wall_manage": "Create and manage ethical walls.",
    "matter.emergency_approve": "Approve or deny emergency matter access requests.",
    "document.upload": "Upload documents to matters.",
    "document.share": "Share documents with clients.",
    "ai.query": "Ask AI questions about matter content.",
    "ai.approve": "Approve or reject AI-generated output before it is authoritative.",
    "court_prep.manage": "Manage court events, preparation checklists, and deadlines.",
    "billing.invoice_view": "View client invoices and payments.",
    "billing.invoice_manage": "Create, issue and void client invoices and record payments.",
    "contract.manage": "Create contracts and templates and send them for e-signature.",
}


@dataclass(frozen=True)
class OrganizationCreationResult:
    organization: Organization
    membership: OrganizationMembership


def _unique_slug(name: str) -> str:
    base_slug = slugify(name)[:70] or "organization"
    slug = base_slug
    suffix = 2
    while Organization.objects.filter(slug=slug).exists():
        slug = f"{base_slug[: 70 - len(str(suffix)) - 1]}-{suffix}"
        suffix += 1
    return slug


@transaction.atomic
def create_organization(
    *,
    owner,
    name: str,
    timezone: str = "",
    home_region: str | None = None,
    organization_type: str = Organization.OrganizationType.LAW_FIRM,
    country: str | None = None,
    default_language: str | None = None,
    working_languages: list[str] | None = None,
) -> OrganizationCreationResult:
    """Country defaults to the owner's profile country (then the US). Raises
    CountryNotAvailableError for countries still on the waitlist."""
    if not country:
        owner_profile = getattr(owner, "profile", None)
        country = getattr(owner_profile, "country_id", None) or FALLBACK_COUNTRY
    country_row = get_country(country, required=True)
    if country_row is None:  # unreachable with required=True; narrows the type
        raise ValidationError("Country is required.")
    ensure_workspaces_allowed(country_row)
    language_row = get_language(default_language) or default_ui_language(country_row)
    languages = get_languages(working_languages)
    if language_row not in languages:
        languages.insert(0, language_row)
    organization = Organization.objects.create(
        name=name,
        slug=_unique_slug(name),
        organization_type=organization_type,
        timezone=timezone or country_row.default_timezone,
        # Data placement follows the country's region policy, never client input alone.
        home_region=home_region or country_row.data_region,
        country=country_row,
        default_language=language_row,
        currency_code=country_row.currency_code,
    )
    organization.working_languages.set(languages)
    owner_role = Role.objects.create(
        organization=organization,
        key="firm_owner",
        name="Firm Owner",
        description="Full organization administration authority.",
        is_system=True,
    )
    for code, description in FIRM_OWNER_PERMISSIONS.items():
        permission, _ = Permission.objects.get_or_create(
            code=code, defaults={"description": description}
        )
        RolePermission.objects.get_or_create(role=owner_role, permission=permission)
    membership = OrganizationMembership.objects.create(
        organization=organization,
        user=owner,
        role=owner_role,
    )
    if organization_type != Organization.OrganizationType.INDIVIDUAL:
        # Gives firm owners a role to assign new hires to immediately, with case-work access
        # but none of the organization-administration permissions reserved for firm_owner.
        attorney_role = Role.objects.create(
            organization=organization,
            key="attorney",
            name="Attorney",
            description="Case work access: clients, matters, documents, AI, and court prep.",
            is_system=True,
        )
        for code, description in ATTORNEY_PERMISSIONS.items():
            permission, _ = Permission.objects.get_or_create(
                code=code, defaults={"description": description}
            )
            RolePermission.objects.get_or_create(role=attorney_role, permission=permission)
    from apps.billing.services import start_default_subscription

    start_default_subscription(organization=organization)
    record_audit_event(
        action="organization.created",
        resource_type="organization",
        resource_id=organization.id,
        organization_id=organization.id,
        actor_id=owner.id,
        metadata={"country": country_row.code, "launch_status": country_row.launch_status},
    )
    record_outbox_event(
        event_type="organization.created",
        resource_type="organization",
        resource_id=organization.id,
        organization_id=organization.id,
        actor_id=owner.id,
        payload={"organization_id": str(organization.id)},
    )
    return OrganizationCreationResult(organization=organization, membership=membership)


@transaction.atomic
def invite_member(*, organization: Organization, invited_by, email: str, role: Role) -> str:
    if role.organization_id != organization.id:
        raise ValidationError("Role does not belong to this organization.")
    from apps.billing.services import enforce_seat_limit

    enforce_seat_limit(organization=organization)
    raw_token = secrets.token_urlsafe(32)
    invitation = OrganizationInvitation.objects.create(
        organization=organization,
        email=email.lower(),
        role=role,
        invited_by=invited_by,
        token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
        expires_at=timezone.now() + timedelta(days=7),
    )
    transaction.on_commit(
        lambda: send_email(
            key="organization.invitation",
            recipient=invitation.email,
            organization=organization.name,
            inviter=f"{invited_by.first_name} {invited_by.last_name}".strip() or invited_by.email,
            role=role.name,
            link=frontend_link("/join", token=raw_token),
        )
    )
    record_audit_event(
        action="organization.invitation_created",
        resource_type="invitation",
        resource_id=invitation.id,
        organization_id=organization.id,
        actor_id=invited_by.id,
    )
    record_outbox_event(
        event_type="organization.invitation_created",
        resource_type="invitation",
        resource_id=invitation.id,
        organization_id=organization.id,
        actor_id=invited_by.id,
        payload={"email": invitation.email},
    )
    return raw_token


@transaction.atomic
def accept_invitation(*, user, token: str) -> OrganizationMembership:
    from apps.accounts.services import require_verified_email

    require_verified_email(user)
    invitation = (
        OrganizationInvitation.objects.select_for_update()
        .select_related("role")
        .filter(
            token_hash=hashlib.sha256(token.encode()).hexdigest(),
            accepted_at__isnull=True,
            expires_at__gt=timezone.now(),
        )
        .first()
    )
    if invitation is None or invitation.email.lower() != user.email.lower():
        raise ValidationError("Invitation is invalid, expired, or not addressed to this user.")
    membership, _ = OrganizationMembership.objects.update_or_create(
        organization=invitation.organization,
        user=user,
        defaults={"role": invitation.role, "is_active": True, "deactivated_at": None},
    )
    invitation.accepted_at = timezone.now()
    invitation.save(update_fields=["accepted_at"])
    record_audit_event(
        action="organization.invitation_accepted",
        resource_type="invitation",
        resource_id=invitation.id,
        organization_id=invitation.organization_id,
        actor_id=user.id,
    )
    return membership


@transaction.atomic
def set_direct_permission(
    *, membership: OrganizationMembership, permission: Permission, effect: str, expires_at=None
) -> UserPermission:
    if permission not in Permission.objects.filter(id=permission.id):
        raise ValidationError("Unknown permission.")
    direct_permission, _ = UserPermission.objects.update_or_create(
        membership=membership,
        permission=permission,
        defaults={"effect": effect, "expires_at": expires_at},
    )
    return direct_permission


def list_members(*, organization: Organization) -> list[OrganizationMembership]:
    return list(
        OrganizationMembership.objects.select_related("user", "role")
        .filter(organization=organization, is_active=True)
        .order_by("joined_at")
    )


@transaction.atomic
def create_firm_member(
    *,
    organization: Organization,
    created_by,
    email: str,
    first_name: str,
    last_name: str,
    role: Role,
    temporary_password: str = "",
):
    """Directly creates a lawyer's account under the firm, rather than requiring a
    self-service invite-accept round trip: the firm admin picks the name, email, and role,
    and the account is immediately active. The new member sets their own password via the
    same reset-token flow used for "forgot password".
    """
    from apps.accounts.models import PasswordResetToken, User, UserProfile

    if role.organization_id != organization.id:
        raise ValidationError("Role does not belong to this organization.")
    if User.objects.filter(email__iexact=email).exists():
        raise ValidationError("A user with this email already exists.")

    from apps.billing.services import enforce_seat_limit

    enforce_seat_limit(organization=organization)

    if temporary_password:
        # The admin hands this over in person; it must be changed at first sign-in.
        from django.contrib.auth.password_validation import validate_password

        validate_password(temporary_password)
    user = User.objects.create_user(
        email=email,
        password=temporary_password or secrets.token_urlsafe(18),
        first_name=first_name,
        last_name=last_name,
    )
    if temporary_password:
        user.must_change_password = True
        user.save(update_fields=["must_change_password"])
    UserProfile.objects.create(user=user, display_name=f"{first_name} {last_name}".strip())
    user.is_email_verified = True
    user.save(update_fields=["is_email_verified"])
    membership = OrganizationMembership.objects.create(
        organization=organization, user=user, role=role
    )

    raw_token = secrets.token_urlsafe(32)
    if temporary_password:
        transaction.on_commit(
            lambda: send_email(
                key="organization.member_added_direct",
                user=user,
                organization=organization.name,
                inviter=created_by.email,
                role=role.name,
                link=frontend_link("/login"),
            )
        )
    else:
        PasswordResetToken.objects.create(
            user=user,
            token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
            expires_at=timezone.now() + timedelta(hours=72),
        )
        transaction.on_commit(
            lambda: send_email(
                key="organization.member_added",
                user=user,
                organization=organization.name,
                inviter=created_by.email,
                role=role.name,
                link=frontend_link("/set-password", token=raw_token, welcome="1"),
            )
        )
    record_audit_event(
        action="organization.member_created",
        resource_type="user",
        resource_id=user.id,
        organization_id=organization.id,
        actor_id=created_by.id,
    )
    record_outbox_event(
        event_type="organization.member_created",
        resource_type="user",
        resource_id=user.id,
        organization_id=organization.id,
        actor_id=created_by.id,
        payload={"email": user.email},
    )
    return membership, raw_token
