from apps.clients.models import Client
from apps.matters.models import Matter, MatterParticipant


def portal_clients_for_user(user):
    return Client.objects.filter(
        portal_accesses__user=user, portal_accesses__is_active=True
    ).distinct()


def portal_visible_matters(*, client: Client):
    """Matters where this client is an explicit, portal-visible participant — nothing else."""
    matter_ids = MatterParticipant.objects.filter(
        client=client, is_portal_visible=True
    ).values_list("matter_id", flat=True)
    return Matter.objects.filter(id__in=matter_ids, organization_id=client.organization_id)
