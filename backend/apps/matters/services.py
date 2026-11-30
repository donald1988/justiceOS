from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_audit_event
from apps.clients.models import Client
from apps.common.services import record_outbox_event
from apps.organizations.models import Organization, OrganizationMembership

from .models import (
    EmergencyAccessRequest,
    EthicalWall,
    EthicalWallMembership,
    Matter,
    MatterAssignment,
    MatterMessage,
    MatterParticipant,
    MatterPermission,
    TemporaryAccessGrant,
)


@transaction.atomic
def create_matter(
    *,
    organization: Organization,
    created_by,
    client: Client,
    lead_lawyer: OrganizationMembership,
    title: str,
    matter_number: str = "",
    matter_type: str = "",
    practice_area=None,
    court: str = "",
    judge: str = "",
    stage: str = "",
    priority: str = Matter.Priority.MEDIUM,
    description: str = "",
) -> Matter:
    if client.organization_id != organization.id:
        raise ValidationError("Client does not belong to this organization.")
    if lead_lawyer.organization_id != organization.id:
        raise ValidationError("Lead lawyer membership does not belong to this organization.")
    if not matter_number:
        sequence = Matter.objects.for_organization(organization.id).count() + 1
        matter_number = f"M-{sequence:05d}"
    matter = Matter.objects.create(
        organization=organization,
        matter_number=matter_number,
        title=title,
        client=client,
        matter_type=matter_type,
        practice_area=practice_area,
        court=court,
        judge=judge,
        stage=stage,
        priority=priority,
        lead_lawyer=lead_lawyer,
        description=description,
        created_by=created_by,
    )
    MatterAssignment.objects.create(
        matter=matter, membership=lead_lawyer, assignment_role=MatterAssignment.AssignmentRole.OWNER
    )
    record_audit_event(
        action="matter.created",
        resource_type="matter",
        resource_id=matter.id,
        organization_id=organization.id,
        actor_id=created_by.id,
    )
    record_outbox_event(
        event_type="matter.created",
        resource_type="matter",
        resource_id=matter.id,
        organization_id=organization.id,
        actor_id=created_by.id,
        payload={"matter_id": str(matter.id)},
    )
    return matter


@transaction.atomic
def assign_member(
    *, matter: Matter, membership: OrganizationMembership, assignment_role: str, assigned_by
) -> MatterAssignment:
    if membership.organization_id != matter.organization_id:
        raise ValidationError("Membership does not belong to this matter's organization.")
    assignment, _ = MatterAssignment.objects.update_or_create(
        matter=matter,
        membership=membership,
        defaults={"assignment_role": assignment_role, "is_active": True},
    )
    record_audit_event(
        action="matter.assignment_changed",
        resource_type="matter_assignment",
        resource_id=assignment.id,
        organization_id=matter.organization_id,
        actor_id=assigned_by.id,
        metadata={"assignment_role": assignment_role},
    )
    return assignment


@transaction.atomic
def set_matter_permission(
    *, matter: Matter, membership: OrganizationMembership, effect: str, changed_by, expires_at=None
) -> MatterPermission:
    if membership.organization_id != matter.organization_id:
        raise ValidationError("Membership does not belong to this matter's organization.")
    permission, _ = MatterPermission.objects.update_or_create(
        matter=matter,
        membership=membership,
        defaults={"effect": effect, "expires_at": expires_at},
    )
    record_audit_event(
        action="matter.permission_changed",
        resource_type="matter_permission",
        resource_id=permission.id,
        organization_id=matter.organization_id,
        actor_id=changed_by.id,
        metadata={"effect": effect},
    )
    return permission


@transaction.atomic
def create_ethical_wall(
    *, matter: Matter, reason: str, created_by, membership_ids: list
) -> EthicalWall:
    wall = EthicalWall.objects.create(matter=matter, reason=reason, created_by=created_by)
    memberships = OrganizationMembership.objects.filter(
        id__in=membership_ids, organization_id=matter.organization_id
    )
    EthicalWallMembership.objects.bulk_create(
        [
            EthicalWallMembership(ethical_wall=wall, membership=membership)
            for membership in memberships
        ]
    )
    record_audit_event(
        action="matter.ethical_wall_created",
        resource_type="ethical_wall",
        resource_id=wall.id,
        organization_id=matter.organization_id,
        actor_id=created_by.id,
    )
    return wall


@transaction.atomic
def grant_temporary_access(
    *, matter: Matter, membership: OrganizationMembership, granted_by, reason: str, expires_at
) -> TemporaryAccessGrant:
    if membership.organization_id != matter.organization_id:
        raise ValidationError("Membership does not belong to this matter's organization.")
    grant = TemporaryAccessGrant.objects.create(
        matter=matter,
        membership=membership,
        granted_by=granted_by,
        reason=reason,
        expires_at=expires_at,
    )
    record_audit_event(
        action="matter.temporary_access_granted",
        resource_type="temporary_access_grant",
        resource_id=grant.id,
        organization_id=matter.organization_id,
        actor_id=granted_by.id,
    )
    return grant


@transaction.atomic
def request_emergency_access(
    *, matter: Matter, requested_by: OrganizationMembership, reason: str
) -> EmergencyAccessRequest:
    request = EmergencyAccessRequest.objects.create(
        matter=matter, requested_by=requested_by, reason=reason
    )
    record_audit_event(
        action="matter.emergency_access_requested",
        resource_type="emergency_access_request",
        resource_id=request.id,
        organization_id=matter.organization_id,
        actor_id=requested_by.user_id,
    )
    return request


@transaction.atomic
def decide_emergency_access(
    *, request: EmergencyAccessRequest, approve: bool, decided_by, grant_duration: timedelta
) -> EmergencyAccessRequest:
    """Approval grants a bounded TemporaryAccessGrant; it never overrides an active ethical wall."""
    request.status = (
        EmergencyAccessRequest.Status.APPROVED if approve else EmergencyAccessRequest.Status.DENIED
    )
    request.decided_by = decided_by
    request.decided_at = timezone.now()
    if approve:
        request.expires_at = timezone.now() + grant_duration
        grant_temporary_access(
            matter=request.matter,
            membership=request.requested_by,
            granted_by=decided_by,
            reason=f"Emergency access: {request.reason}",
            expires_at=request.expires_at,
        )
    request.save(update_fields=["status", "decided_by", "decided_at", "expires_at"])
    record_audit_event(
        action="matter.emergency_access_decided",
        resource_type="emergency_access_request",
        resource_id=request.id,
        organization_id=request.matter.organization_id,
        actor_id=decided_by.id,
        metadata={"status": request.status},
    )
    return request


def post_matter_message(
    *, matter: Matter, author, author_is_client: bool, body: str
) -> MatterMessage:
    message = MatterMessage.objects.create(
        matter=matter, author=author, author_is_client=author_is_client, body=body
    )
    record_audit_event(
        action="matter.message_posted",
        resource_type="matter_message",
        resource_id=message.id,
        organization_id=matter.organization_id,
        actor_id=author.id,
    )
    record_outbox_event(
        event_type="matter.message_posted",
        resource_type="matter_message",
        resource_id=message.id,
        organization_id=matter.organization_id,
        actor_id=author.id,
        payload={"matter_id": str(matter.id), "author_is_client": author_is_client},
    )
    _notify_message(
        matter=matter, message=message, author=author, author_is_client=author_is_client
    )
    return message


def _notify_message(*, matter: Matter, message: MatterMessage, author, author_is_client: bool):
    """The other side of the thread: assigned firm members (minus walled-off ones) for a client
    message; portal users of portal-visible participants for a firm message. No message body
    is copied into the notice."""
    from apps.clients.models import ClientPortalAccess
    from apps.notifications.services import notify_users

    if author_is_client:
        walled = EthicalWallMembership.objects.filter(
            ethical_wall__matter=matter, ethical_wall__is_active=True
        ).values_list("membership_id", flat=True)
        memberships = MatterAssignment.objects.filter(matter=matter, is_active=True).exclude(
            membership_id__in=walled
        )
        user_ids = set(memberships.values_list("membership__user_id", flat=True))
        if matter.lead_lawyer_id and matter.lead_lawyer_id not in set(walled):
            user_ids.add(matter.lead_lawyer.user_id)
        link = f"/matters/{matter.id}"
    else:
        client_ids = MatterParticipant.objects.filter(
            matter=matter, is_portal_visible=True
        ).values_list("client_id", flat=True)
        user_ids = set(
            ClientPortalAccess.objects.filter(client_id__in=client_ids, is_active=True).values_list(
                "user_id", flat=True
            )
        )
        first_client = matter.client_id
        link = f"/portal/clients/{first_client}/matters/{matter.id}"
    user_ids.discard(author.id)
    author_name = f"{author.first_name} {author.last_name}".strip() or "Someone"
    notify_users(
        user_ids=user_ids,
        organization_id=matter.organization_id,
        kind="MESSAGE_RECEIVED",
        params={"author": author_name, "matter": matter.title},
        title=f"New message from {author_name} on {matter.title}",
        link=link,
        resource_type="matter_message",
        resource_id=message.id,
    )
