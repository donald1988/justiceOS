"""Client-portal authorization, kept separate from internal has_matter_access.

Per docs/permissions.md. No parallel authorization *model* is introduced: this reuses
the same `MatterParticipant`/`DocumentShare` state that internal document access
already checks (apps.documents.policies).
"""

from apps.clients.models import Client, ClientPortalAccess
from apps.matters.models import Matter, MatterParticipant


def has_portal_access(*, user, client: Client) -> bool:
    return ClientPortalAccess.objects.filter(client=client, user=user, is_active=True).exists()


def client_can_view_matter(*, client: Client, matter: Matter) -> bool:
    return MatterParticipant.objects.filter(
        matter=matter, client=client, is_portal_visible=True
    ).exists()
