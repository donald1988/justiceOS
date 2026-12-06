"""Firm administration: members and seats, invitations, roles and permissions, security policy.

The rules a law firm needs, enforced here rather than in the UI:
- nobody can deactivate themselves or lock the firm out: the last active firm owner can't be
  removed or demoted, and only a firm owner can make someone a firm owner;
- nobody can grant a permission they don't hold themselves (no privilege escalation through roles);
- seats follow the plan: adding, inviting and reactivating members respect the seat limit;
- a departing lawyer's open matters must be handed to an active colleague (client work is never
  left without a responsible lawyer), and their sessions are ended immediately;
- the firm's two-factor policy can only be switched on by someone who already uses it.
Every change is written to the audit log.
"""

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.audit.services import record_audit_event

from .models import (
    Organization,
    OrganizationInvitation,
    OrganizationMembership,
    Permission,
    Role,
    RolePermission,
)
from .policies import has_permission
from .services import FIRM_OWNER_PERMISSIONS

OWNER_ROLE = "firm_owner"

# Permission catalog, grouped the way a firm thinks about it. Codes not listed fall in "Other".
PERMISSION_GROUPS: list[tuple[str, list[str]]] = [
    ("clients", ["client.view", "client.create", "client.portal_invite"]),
    (
        "matters",
        [
            "matter.create",
            "matter.permission_manage",
            "matter.ethical_wall_manage",
            "matter.emergency_approve",
        ],
    ),
    ("documents", ["document.upload", "document.share", "contract.manage"]),
    ("court", ["court_prep.manage"]),
    ("ai", ["ai.query", "ai.approve"]),
    ("billing", ["billing.invoice_view", "billing.invoice_manage", "organization.billing_manage"]),
    (
        "administration",
        [
            "user.invite",
            "user.role_assign",
            "organization.manage",
            "organization.security_manage",
            "audit.view",
            "professional.manage",
        ],
    ),
]

# Starting points for the roles law firms usually have; the admin can adjust them.
ROLE_PRESETS: dict[str, dict] = {
    "paralegal": {
        "name": "Paralegal",
        "description": "Prepares documents and deadlines on matters; no billing or admin.",
        "permissions": [
            "client.view",
            "document.upload",
            "court_prep.manage",
            "ai.query",
        ],
    },
    "legal_assistant": {
        "name": "Legal assistant",
        "description": "Front office: clients, scheduling, documents and client portal invites.",
        "permissions": ["client.view", "client.create", "client.portal_invite", "document.upload"],
    },
    "billing": {
        "name": "Billing / accounts",
        "description": "Invoices and payments only.",
        "permissions": ["client.view", "billing.invoice_view", "billing.invoice_manage"],
    },
    "read_only": {
        "name": "Read-only",
        "description": "Sees clients and the matters they're assigned to; changes nothing.",
        "permissions": ["client.view", "billing.invoice_view"],
    },
}


def user_has_mfa(user) -> bool:
    configuration = getattr(user, "mfa_configuration", None)
    try:
        return bool(configuration and configuration.is_confirmed)
    except Exception:  # noqa: BLE001 - a missing related row means "no MFA"
        return False


def is_owner(membership: OrganizationMembership) -> bool:
    return membership.role.key == OWNER_ROLE


def _active_owner_count(organization_id) -> int:
    return OrganizationMembership.objects.filter(
        organization_id=organization_id, is_active=True, role__key=OWNER_ROLE
    ).count()


def _require(membership: OrganizationMembership, code: str) -> None:
    if not has_permission(membership=membership, permission_code=code):
        raise PermissionError(code)


def _audit(action: str, actor: OrganizationMembership, *, resource_type: str, resource_id, **meta):
    record_audit_event(
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        organization_id=actor.organization_id,
        actor_id=actor.user_id,
        metadata=meta,
    )


def capabilities(membership: OrganizationMembership) -> dict[str, bool]:
    def can(code: str) -> bool:
        return has_permission(membership=membership, permission_code=code)

    return {
        "manage_members": can("user.invite"),
        "assign_roles": can("user.role_assign"),
        "manage_security": can("organization.security_manage"),
        "view_audit": can("audit.view"),
        "manage_billing": can("organization.billing_manage"),
    }


def permission_codes_of(membership: OrganizationMembership) -> set[str]:
    codes = set(
        RolePermission.objects.filter(role=membership.role).values_list(
            "permission__code", flat=True
        )
    )
    return {code for code in codes if has_permission(membership=membership, permission_code=code)}


# --- overview -----------------------------------------------------------------------------------


def seat_summary(organization: Organization) -> dict:
    from apps.billing.services import current_subscription, seat_usage

    subscription = current_subscription(organization=organization)
    pending = OrganizationInvitation.objects.filter(
        organization=organization, accepted_at__isnull=True, expires_at__gt=timezone.now()
    ).count()
    return {
        "used": seat_usage(organization=organization),
        "pending_invitations": pending,
        "limit": subscription.plan.seat_limit,
        "plan_name": subscription.plan.name,
    }


def members_with_details(organization: Organization, *, include_inactive: bool = True):
    from apps.accounts.models import UserSession

    queryset = (
        OrganizationMembership.objects.filter(organization=organization)
        .select_related("user", "role", "user__mfa_configuration")
        .annotate(
            open_matters=Count(
                "led_matters", filter=~Q(led_matters__status__in=["CLOSED", "ARCHIVED"])
            )
        )
        .order_by("-is_active", "user__first_name", "user__last_name")
    )
    if not include_inactive:
        queryset = queryset.filter(is_active=True)
    members: list[Any] = list(queryset)
    sessions = dict(
        UserSession.objects.filter(
            user_id__in=[member.user_id for member in members], revoked_at__isnull=True
        )
        .values_list("user_id")
        .annotate(total=Count("id"))
        .values_list("user_id", "total")
    )
    for member in members:
        member.active_sessions = sessions.get(member.user_id, 0)
        member.has_mfa = user_has_mfa(member.user)
    return members


# --- members ------------------------------------------------------------------------------------


@transaction.atomic
def change_role(*, actor: OrganizationMembership, target: OrganizationMembership, role: Role):
    _require(actor, "user.role_assign")
    if (
        role.organization_id != actor.organization_id
        or target.organization_id != actor.organization_id
    ):
        raise ValidationError("Member or role not found.")
    if role.key == OWNER_ROLE and not is_owner(actor):
        raise ValidationError("Only a firm owner can make someone a firm owner.")
    if is_owner(target) and role.key != OWNER_ROLE:
        if not is_owner(actor):
            raise ValidationError("Only a firm owner can change another owner's role.")
        if target.is_active and _active_owner_count(actor.organization_id) <= 1:
            raise ValidationError("The firm needs at least one active owner.")
    missing = _role_codes(role) - permission_codes_of(actor)
    if missing and not is_owner(actor):
        raise ValidationError("You can't give someone permissions you don't have yourself.")
    previous = target.role.name
    target.role = role
    target.save(update_fields=["role"])
    _audit(
        "organization.member_role_changed",
        actor,
        resource_type="membership",
        resource_id=target.id,
        previous=previous,
        role=role.name,
    )
    return target


def _end_sessions(user) -> int:
    from apps.accounts.models import UserSession

    return UserSession.objects.filter(user=user, revoked_at__isnull=True).update(
        revoked_at=timezone.now()
    )


@transaction.atomic
def deactivate_member(
    *,
    actor: OrganizationMembership,
    target: OrganizationMembership,
    transfer_to: OrganizationMembership | None = None,
):
    """Offboarding: seat freed, sessions ended, open matters handed to a colleague.
    Their history (documents, notes, audit trail) stays with the firm."""
    from apps.matters.models import Matter

    _require(actor, "user.invite")
    if target.organization_id != actor.organization_id:
        raise ValidationError("Member not found.")
    if target.id == actor.id:
        raise ValidationError("You can't deactivate yourself. Ask another administrator.")
    if not target.is_active:
        raise ValidationError("This member is already deactivated.")
    if is_owner(target):
        if not is_owner(actor):
            raise ValidationError("Only a firm owner can deactivate another owner.")
        if _active_owner_count(actor.organization_id) <= 1:
            raise ValidationError("The firm needs at least one active owner.")
    open_matters = Matter.objects.filter(lead_lawyer=target).exclude(
        status__in=[Matter.Status.CLOSED, Matter.Status.ARCHIVED]
    )
    count = open_matters.count()
    if count:
        if transfer_to is None:
            raise ValidationError(
                f"This member leads {count} open matter(s). Choose who takes them over."
            )
        if (
            transfer_to.organization_id != actor.organization_id
            or not transfer_to.is_active
            or transfer_to.id == target.id
        ):
            raise ValidationError("Choose an active colleague to take over the matters.")
        open_matters.update(lead_lawyer=transfer_to, updated_at=timezone.now())
    target.is_active = False
    target.deactivated_at = timezone.now()
    target.save(update_fields=["is_active", "deactivated_at"])
    ended = _end_sessions(target.user)
    _audit(
        "organization.member_deactivated",
        actor,
        resource_type="membership",
        resource_id=target.id,
        transferred_matters=count,
        transfer_to=str(transfer_to.id) if transfer_to and count else None,
        sessions_ended=ended,
    )
    return target


@transaction.atomic
def reactivate_member(*, actor: OrganizationMembership, target: OrganizationMembership):
    from apps.billing.services import enforce_seat_limit

    _require(actor, "user.invite")
    if target.organization_id != actor.organization_id:
        raise ValidationError("Member not found.")
    if target.is_active:
        return target
    if is_owner(target) and not is_owner(actor):
        raise ValidationError("Only a firm owner can reactivate an owner.")
    enforce_seat_limit(organization=actor.organization)
    target.is_active = True
    target.deactivated_at = None
    target.save(update_fields=["is_active", "deactivated_at"])
    _audit(
        "organization.member_reactivated", actor, resource_type="membership", resource_id=target.id
    )
    return target


def sign_out_member(*, actor: OrganizationMembership, target: OrganizationMembership) -> int:
    """Ends every session of the member (lost laptop, suspected compromise)."""
    if target.id != actor.id:
        _require(actor, "organization.security_manage")
    if target.organization_id != actor.organization_id:
        raise ValidationError("Member not found.")
    ended = _end_sessions(target.user)
    _audit(
        "organization.member_signed_out",
        actor,
        resource_type="membership",
        resource_id=target.id,
        sessions_ended=ended,
    )
    return ended


# --- invitations --------------------------------------------------------------------------------


def pending_invitations(organization: Organization):
    return (
        OrganizationInvitation.objects.filter(organization=organization, accepted_at__isnull=True)
        .select_related("role", "invited_by")
        .order_by("-created_at")
    )


@transaction.atomic
def revoke_invitation(*, actor: OrganizationMembership, invitation: OrganizationInvitation) -> None:
    _require(actor, "user.invite")
    if invitation.organization_id != actor.organization_id or invitation.accepted_at:
        raise ValidationError("Invitation not found.")
    invitation.expires_at = timezone.now()
    invitation.save(update_fields=["expires_at"])
    _audit(
        "organization.invitation_revoked",
        actor,
        resource_type="invitation",
        resource_id=invitation.id,
    )


def _check_can_assign(actor: OrganizationMembership, role: Role) -> None:
    if role.organization_id != actor.organization_id:
        raise ValidationError("Role not found.")
    if role.key == OWNER_ROLE and not is_owner(actor):
        raise ValidationError("Only a firm owner can make someone a firm owner.")
    if not is_owner(actor) and _role_codes(role) - permission_codes_of(actor):
        raise ValidationError("You can't give someone permissions you don't have yourself.")


def invite(*, actor: OrganizationMembership, email: str, role: Role) -> OrganizationInvitation:
    from .services import invite_member

    _require(actor, "user.invite")
    _check_can_assign(actor, role)
    email = email.strip().lower()
    if OrganizationMembership.objects.filter(
        organization_id=actor.organization_id, user__email__iexact=email, is_active=True
    ).exists():
        raise ValidationError("This person is already a member of the firm.")
    # A new invitation replaces any pending one to the same address.
    OrganizationInvitation.objects.filter(
        organization_id=actor.organization_id,
        email=email,
        accepted_at__isnull=True,
        expires_at__gt=timezone.now(),
    ).update(expires_at=timezone.now())
    invite_member(organization=actor.organization, invited_by=actor.user, email=email, role=role)
    return OrganizationInvitation.objects.filter(
        organization_id=actor.organization_id, email=email
    ).latest("created_at")


# --- roles --------------------------------------------------------------------------------------


def _role_codes(role: Role) -> set[str]:
    return set(role.role_permissions.values_list("permission__code", flat=True))


def _validated_codes(actor: OrganizationMembership, codes) -> list[Permission]:
    codes = sorted(set(codes))
    known = {code: permission for code, permission in _catalog().items()}
    unknown = [code for code in codes if code not in known]
    if unknown:
        raise ValidationError(f"Unknown permission(s): {', '.join(unknown)}.")
    if not is_owner(actor):
        beyond = set(codes) - permission_codes_of(actor)
        if beyond:
            raise ValidationError("You can't grant permissions you don't have yourself.")
    return [known[code] for code in codes]


def _catalog() -> dict[str, Permission]:
    for code, description in FIRM_OWNER_PERMISSIONS.items():
        Permission.objects.get_or_create(code=code, defaults={"description": description})
    return {
        permission.code: permission
        for permission in Permission.objects.filter(code__in=FIRM_OWNER_PERMISSIONS)
    }


def permission_catalog() -> list[dict]:
    catalog = _catalog()
    grouped = {code for _, codes in PERMISSION_GROUPS for code in codes}
    groups = [
        {
            "key": key,
            "permissions": [
                {"code": code, "description": catalog[code].description}
                for code in codes
                if code in catalog
            ],
        }
        for key, codes in PERMISSION_GROUPS
    ]
    other = [code for code in catalog if code not in grouped]
    if other:
        groups.append(
            {
                "key": "other",
                "permissions": [
                    {"code": code, "description": catalog[code].description} for code in other
                ],
            }
        )
    return groups


def _unique_key(organization_id, name: str) -> str:
    import re

    base = re.sub(r"[^a-z]+", "_", name.lower()).strip("_")[:50] or "role"
    key, suffix = base, 2
    while Role.objects.filter(organization_id=organization_id, key=key).exists():
        key, suffix = f"{base}_{'x' * suffix}"[:64], suffix + 1
    return key


@transaction.atomic
def save_role(
    *,
    actor: OrganizationMembership,
    name: str,
    description: str,
    permission_codes,
    role: Role | None = None,
) -> Role:
    _require(actor, "user.role_assign")
    name = " ".join(str(name).split())[:128]
    if not name:
        raise ValidationError("Give the role a name.")
    if role is not None:
        if role.organization_id != actor.organization_id:
            raise ValidationError("Role not found.")
        if role.key == OWNER_ROLE:
            raise ValidationError("The Firm Owner role always has every permission.")
    duplicates = Role.objects.filter(organization_id=actor.organization_id, name__iexact=name)
    if role is not None:
        duplicates = duplicates.exclude(id=role.id)
    if duplicates.exists():
        raise ValidationError("Another role already has this name.")
    permissions = _validated_codes(actor, permission_codes)
    if role is None:
        role = Role.objects.create(
            organization_id=actor.organization_id,
            key=_unique_key(actor.organization_id, name),
            name=name,
            description=str(description)[:500],
        )
        action = "organization.role_created"
    else:
        role.name, role.description = name, str(description)[:500]
        role.save(update_fields=["name", "description"])
        action = "organization.role_updated"
    RolePermission.objects.filter(role=role).exclude(permission__in=permissions).delete()
    for permission in permissions:
        RolePermission.objects.get_or_create(role=role, permission=permission)
    _audit(
        action,
        actor,
        resource_type="role",
        resource_id=role.id,
        name=role.name,
        permissions=[permission.code for permission in permissions],
    )
    return role


@transaction.atomic
def delete_role(*, actor: OrganizationMembership, role: Role) -> None:
    _require(actor, "user.role_assign")
    if role.organization_id != actor.organization_id:
        raise ValidationError("Role not found.")
    if role.is_system:
        raise ValidationError("Built-in roles can't be deleted.")
    if role.memberships.exists() or role.invitations.filter(accepted_at__isnull=True).exists():
        raise ValidationError("Move everyone off this role (and cancel its invitations) first.")
    _audit(
        "organization.role_deleted",
        actor,
        resource_type="role",
        resource_id=role.id,
        name=role.name,
    )
    RolePermission.objects.filter(role=role).delete()
    role.delete()


# --- security -----------------------------------------------------------------------------------


@transaction.atomic
def set_security_policy(*, actor: OrganizationMembership, require_mfa: bool) -> Organization:
    _require(actor, "organization.security_manage")
    organization = actor.organization
    if require_mfa and not user_has_mfa(actor.user):
        raise ValidationError(
            "Turn on two-factor authentication for your own account first, so you don't lock "
            "yourself out."
        )
    organization.require_mfa = bool(require_mfa)
    organization.save(update_fields=["require_mfa", "updated_at"])
    _audit(
        "organization.security_policy_changed",
        actor,
        resource_type="organization",
        resource_id=organization.id,
        require_mfa=organization.require_mfa,
    )
    return organization


# --- compliance ---------------------------------------------------------------------------------

EXPIRY_WARNING_DAYS = 60


def _credential_state(credential, today) -> str:
    if credential.status == "REJECTED":
        return "rejected"
    if credential.expires_at and credential.expires_at < today:
        return "expired"
    if credential.status != "VERIFIED":
        return "pending"
    if credential.expires_at and (credential.expires_at - today).days <= EXPIRY_WARNING_DAYS:
        return "expiring"
    return "valid"


def compliance_report(organization: Organization) -> dict:
    from apps.matters.models import EthicalWall
    from apps.professionals.models import LegalProfessional

    today = timezone.localdate()
    members = members_with_details(organization, include_inactive=False)
    professionals = {
        professional.user_id: professional
        for professional in LegalProfessional.objects.filter(organization=organization)
        .select_related("professional_type")
        .prefetch_related("credentials")
    }
    people = []
    for member in members:
        professional = professionals.get(member.user_id)
        credentials = [
            {
                "type": credential.get_credential_type_display(),
                "jurisdiction": credential.jurisdiction_label,
                "identifier": credential.identifier,
                "expires_at": credential.expires_at,
                "state": _credential_state(credential, today),
            }
            for credential in (professional.credentials.all() if professional else [])
        ]
        states = {credential["state"] for credential in credentials}
        if not credentials:
            licence = "missing"
        elif "expired" in states and "valid" not in states and "expiring" not in states:
            licence = "expired"
        elif "expiring" in states:
            licence = "expiring"
        elif "valid" in states:
            licence = "valid"
        else:
            licence = "pending"
        people.append(
            {
                "membership_id": str(member.id),
                "name": f"{member.user.first_name} {member.user.last_name}".strip()
                or member.user.email,
                "role": member.role.name,
                "profession": professional.professional_type.display_name if professional else "",
                "has_mfa": member.has_mfa,
                "licence": licence,
                "credentials": credentials,
                "open_matters": member.open_matters,
            }
        )
    walls = (
        EthicalWall.objects.filter(matter__organization=organization, is_active=True)
        .select_related("matter", "created_by")
        .prefetch_related("members__membership__user")
        .order_by("-created_at")
    )
    return {
        "expiry_warning_days": EXPIRY_WARNING_DAYS,
        "require_mfa": organization.require_mfa,
        "people": people,
        "ethical_walls": [
            {
                "id": str(wall.id),
                "matter": f"{wall.matter.matter_number} {wall.matter.title}",
                "matter_id": str(wall.matter_id),
                "reason": wall.reason,
                "created_at": wall.created_at,
                "screened": [
                    f"{entry.membership.user.first_name} {entry.membership.user.last_name}".strip()
                    or entry.membership.user.email
                    for entry in wall.members.all()
                ],
            }
            for wall in walls
        ],
    }
