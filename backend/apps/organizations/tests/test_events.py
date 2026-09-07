import pytest
from django.contrib.auth import get_user_model

from apps.audit.models import AuditEvent
from apps.common.models import OutboxEvent
from apps.organizations.services import create_organization


@pytest.mark.django_db
def test_organization_creation_records_audit_and_outbox_events() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")

    result = create_organization(owner=owner, name="Security Firm", timezone="America/New_York")

    assert AuditEvent.objects.filter(
        organization=result.organization, action="organization.created"
    ).exists()
    assert OutboxEvent.objects.filter(
        organization=result.organization, event_type="organization.created"
    ).exists()


@pytest.mark.django_db
def test_audit_events_cannot_be_updated_or_deleted() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Audit Firm", timezone="America/New_York")
    event = AuditEvent.objects.get(organization=result.organization)
    event.action = "tampered"

    with pytest.raises(RuntimeError, match="immutable"):
        event.save()
    with pytest.raises(RuntimeError, match="cannot be deleted"):
        event.delete()
