from apps.matters.models import MatterParticipant
from apps.matters.policies import has_matter_access

from .models import Document, DocumentShare


def has_document_access(*, membership, document: Document) -> bool:
    """Internal viewing follows the same precedence as the owning matter."""
    return has_matter_access(membership=membership, matter=document.matter)


def client_can_access_document(*, client, document: Document) -> bool:
    """A client needs both portal-visible participation and an active explicit share."""
    participant_visible = MatterParticipant.objects.filter(
        matter=document.matter, client=client, is_portal_visible=True
    ).exists()
    if not participant_visible:
        return False
    return DocumentShare.objects.filter(document=document, client=client, is_active=True).exists()
