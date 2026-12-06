"""Firm administration API (/api/v1/organizations/admin/...). Rules live in firm_admin.py."""

from django.core.exceptions import ValidationError
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import firm_admin
from .models import OrganizationInvitation, OrganizationMembership, Role


def _actor(request):
    scope = getattr(request, "tenant_scope", None)
    if scope is None:
        return None
    return (
        OrganizationMembership.objects.select_related("organization", "role", "user")
        .filter(id=scope.membership_id, user=request.user, is_active=True)
        .first()
    )


def _denied(message: str = "Firm administration access denied.") -> Response:
    return Response({"detail": message}, status=status.HTTP_403_FORBIDDEN)


def _bad(error: ValidationError) -> Response:
    return Response({"detail": " ".join(error.messages)}, status=status.HTTP_400_BAD_REQUEST)


def _run(action):
    try:
        return action()
    except PermissionError:
        return _denied()
    except ValidationError as error:
        return _bad(error)


def _member_row(member: OrganizationMembership, actor: OrganizationMembership) -> dict:
    user = member.user
    return {
        "id": str(member.id),
        "user_id": str(user.id),
        "name": f"{user.first_name} {user.last_name}".strip() or user.email,
        "email": user.email,
        "role": {"id": str(member.role_id), "name": member.role.name, "key": member.role.key},
        "is_active": member.is_active,
        "is_me": member.id == actor.id,
        "joined_at": member.joined_at,
        "deactivated_at": member.deactivated_at,
        "last_login": user.last_login,
        "has_mfa": getattr(member, "has_mfa", firm_admin.user_has_mfa(user)),
        "active_sessions": getattr(member, "active_sessions", 0),
        "open_matters": getattr(member, "open_matters", 0),
    }


def _role_row(role: Role) -> dict:
    return {
        "id": str(role.id),
        "key": role.key,
        "name": role.name,
        "description": role.description,
        "is_system": role.is_system,
        "is_owner": role.key == firm_admin.OWNER_ROLE,
        "permissions": sorted(role.role_permissions.values_list("permission__code", flat=True)),
        "members": role.memberships.filter(is_active=True).count(),
    }


def _invitation_row(invitation: OrganizationInvitation) -> dict:
    from django.utils import timezone

    inviter = invitation.invited_by
    return {
        "id": str(invitation.id),
        "email": invitation.email,
        "role": {"id": str(invitation.role_id), "name": invitation.role.name},
        "invited_by": f"{inviter.first_name} {inviter.last_name}".strip() or inviter.email,
        "created_at": invitation.created_at,
        "expires_at": invitation.expires_at,
        "is_expired": invitation.expires_at <= timezone.now(),
    }


class OverviewView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        actor = _actor(request)
        if actor is None:
            return _denied()
        caps = firm_admin.capabilities(actor)
        if not any(caps.values()):
            return _denied()
        organization = actor.organization
        return Response(
            {
                "organization": {"id": str(organization.id), "name": organization.name},
                "seats": firm_admin.seat_summary(organization),
                "require_mfa": organization.require_mfa,
                "capabilities": caps,
                "is_owner": firm_admin.is_owner(actor),
                "my_permissions": sorted(firm_admin.permission_codes_of(actor)),
                "i_have_mfa": firm_admin.user_has_mfa(request.user),
            }
        )


class MemberListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        actor = _actor(request)
        if actor is None or not (
            firm_admin.capabilities(actor)["manage_members"]
            or firm_admin.capabilities(actor)["assign_roles"]
            or firm_admin.capabilities(actor)["manage_security"]
        ):
            return _denied()
        members = firm_admin.members_with_details(actor.organization)
        return Response([_member_row(member, actor) for member in members])

    def post(self, request):
        """Add a member directly (account created, set-password link emailed)."""
        from .services import create_firm_member

        actor = _actor(request)
        if actor is None:
            return _denied()
        role = Role.objects.filter(
            id=request.data.get("role_id"), organization_id=actor.organization_id
        ).first()
        if role is None:
            return Response({"detail": "Role not found."}, status=status.HTTP_404_NOT_FOUND)

        def create():
            firm_admin._require(actor, "user.invite")
            firm_admin._check_can_assign(actor, role)
            email = str(request.data.get("email", "")).strip()
            first = str(request.data.get("first_name", "")).strip()[:150]
            last = str(request.data.get("last_name", "")).strip()[:150]
            if not email or not first:
                raise ValidationError("Enter at least a first name and an email.")
            membership, _token = create_firm_member(
                organization=actor.organization,
                created_by=request.user,
                email=email,
                first_name=first,
                last_name=last,
                role=role,
                temporary_password=str(request.data.get("temporary_password", "")),
            )
            return Response(_member_row(membership, actor), status=status.HTTP_201_CREATED)

        return _run(create)


class MemberDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def _target(self, actor, membership_id):
        return (
            OrganizationMembership.objects.select_related("user", "role")
            .filter(id=membership_id, organization_id=actor.organization_id)
            .first()
        )

    def patch(self, request, membership_id):
        actor = _actor(request)
        if actor is None:
            return _denied()
        target = self._target(actor, membership_id)
        role = Role.objects.filter(
            id=request.data.get("role_id"), organization_id=actor.organization_id
        ).first()
        if target is None or role is None:
            return Response({"detail": "Member or role not found."}, status=404)
        return _run(
            lambda: Response(
                _member_row(firm_admin.change_role(actor=actor, target=target, role=role), actor)
            )
        )

    def post(self, request, membership_id, action):
        actor = _actor(request)
        if actor is None:
            return _denied()
        target = self._target(actor, membership_id)
        if target is None:
            return Response({"detail": "Member not found."}, status=404)
        if action == "deactivate":
            transfer = None
            if transfer_id := request.data.get("transfer_to"):
                transfer = OrganizationMembership.objects.filter(
                    id=transfer_id, organization_id=actor.organization_id
                ).first()
            return _run(
                lambda: Response(
                    _member_row(
                        firm_admin.deactivate_member(
                            actor=actor, target=target, transfer_to=transfer
                        ),
                        actor,
                    )
                )
            )
        if action == "reactivate":
            return _run(
                lambda: Response(
                    _member_row(firm_admin.reactivate_member(actor=actor, target=target), actor)
                )
            )
        if action == "sign-out":
            return _run(
                lambda: Response(
                    {"sessions_ended": firm_admin.sign_out_member(actor=actor, target=target)}
                )
            )
        return Response(status=status.HTTP_404_NOT_FOUND)


class InvitationListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        actor = _actor(request)
        if actor is None or not firm_admin.capabilities(actor)["manage_members"]:
            return _denied()
        return Response(
            [
                _invitation_row(invitation)
                for invitation in firm_admin.pending_invitations(actor.organization)
            ]
        )

    def post(self, request):
        actor = _actor(request)
        if actor is None:
            return _denied()
        role = Role.objects.filter(
            id=request.data.get("role_id"), organization_id=actor.organization_id
        ).first()
        if role is None:
            return Response({"detail": "Role not found."}, status=status.HTTP_404_NOT_FOUND)
        email = str(request.data.get("email", "")).strip()
        from django.core.validators import validate_email

        def send():
            validate_email(email)
            invitation = firm_admin.invite(actor=actor, email=email, role=role)
            return Response(_invitation_row(invitation), status=status.HTTP_201_CREATED)

        return _run(send)


class InvitationDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, invitation_id):
        actor = _actor(request)
        if actor is None:
            return _denied()
        invitation = OrganizationInvitation.objects.filter(
            id=invitation_id, organization_id=actor.organization_id
        ).first()
        if invitation is None:
            return Response({"detail": "Invitation not found."}, status=404)

        def revoke():
            firm_admin.revoke_invitation(actor=actor, invitation=invitation)
            return Response(status=status.HTTP_204_NO_CONTENT)

        return _run(revoke)


class RoleAdminListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        actor = _actor(request)
        if actor is None or not any(firm_admin.capabilities(actor).values()):
            return _denied()
        roles = Role.objects.filter(organization_id=actor.organization_id).order_by(
            "-is_system", "name"
        )
        return Response(
            {
                "roles": [_role_row(role) for role in roles],
                "catalog": firm_admin.permission_catalog(),
                "presets": [
                    {"key": key, **preset} for key, preset in firm_admin.ROLE_PRESETS.items()
                ],
            }
        )

    def post(self, request):
        actor = _actor(request)
        if actor is None:
            return _denied()
        return _run(
            lambda: Response(
                _role_row(
                    firm_admin.save_role(
                        actor=actor,
                        name=request.data.get("name", ""),
                        description=request.data.get("description", ""),
                        permission_codes=request.data.get("permissions", []),
                    )
                ),
                status=status.HTTP_201_CREATED,
            )
        )


class RoleAdminDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def put(self, request, role_id):
        actor = _actor(request)
        if actor is None:
            return _denied()
        role = Role.objects.filter(id=role_id, organization_id=actor.organization_id).first()
        if role is None:
            return Response({"detail": "Role not found."}, status=404)
        return _run(
            lambda: Response(
                _role_row(
                    firm_admin.save_role(
                        actor=actor,
                        role=role,
                        name=request.data.get("name", role.name),
                        description=request.data.get("description", role.description),
                        permission_codes=request.data.get("permissions", []),
                    )
                )
            )
        )

    def delete(self, request, role_id):
        actor = _actor(request)
        if actor is None:
            return _denied()
        role = Role.objects.filter(id=role_id, organization_id=actor.organization_id).first()
        if role is None:
            return Response({"detail": "Role not found."}, status=404)

        def remove():
            firm_admin.delete_role(actor=actor, role=role)
            return Response(status=status.HTTP_204_NO_CONTENT)

        return _run(remove)


class SecurityPolicyView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def put(self, request):
        actor = _actor(request)
        if actor is None:
            return _denied()
        require_mfa = request.data.get("require_mfa")
        if not isinstance(require_mfa, bool):
            return Response({"detail": "require_mfa must be true or false."}, status=400)
        return _run(
            lambda: Response(
                {
                    "require_mfa": firm_admin.set_security_policy(
                        actor=actor, require_mfa=require_mfa
                    ).require_mfa
                }
            )
        )


class ComplianceView(APIView):
    """What a managing partner checks: who can legally practise (licences and their expiry),
    who uses two-factor authentication, and which ethical walls are in force."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        actor = _actor(request)
        if actor is None or not any(firm_admin.capabilities(actor).values()):
            return _denied()
        return Response(firm_admin.compliance_report(actor.organization))
