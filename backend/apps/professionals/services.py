from django.core.exceptions import ValidationError
from django.db import transaction

from apps.audit.services import record_audit_event
from apps.common.services import record_outbox_event
from apps.organizations.models import Organization

from .models import (
    LegalProfessional,
    PracticeArea,
    ProfessionalPracticeArea,
    ProfessionalPreference,
    ProfessionalProfileHistory,
    ProfessionalType,
)


@transaction.atomic
def create_legal_professional(
    *, organization: Organization, user, professional_type: ProfessionalType
) -> LegalProfessional:
    if LegalProfessional.objects.filter(organization=organization, user=user).exists():
        raise ValidationError("A professional profile already exists for this organization.")
    legal_professional = LegalProfessional.objects.create(
        organization=organization, user=user, professional_type=professional_type
    )
    ProfessionalPreference.objects.create(legal_professional=legal_professional)
    record_audit_event(
        action="professional.profile_created",
        resource_type="legal_professional",
        resource_id=legal_professional.id,
        organization_id=organization.id,
        actor_id=user.id,
    )
    record_outbox_event(
        event_type="professional.profile_created",
        resource_type="legal_professional",
        resource_id=legal_professional.id,
        organization_id=organization.id,
        actor_id=user.id,
        payload={"professional_type": professional_type.code},
    )
    return legal_professional


@transaction.atomic
def update_professional_type(
    *, legal_professional: LegalProfessional, new_type: ProfessionalType, changed_by
) -> LegalProfessional:
    """Personalization change only; never touches Role/Permission/OrganizationMembership."""
    previous_type = legal_professional.professional_type
    if previous_type.id == new_type.id:
        return legal_professional
    legal_professional.professional_type = new_type
    legal_professional.save(update_fields=["professional_type", "updated_at"])
    ProfessionalProfileHistory.objects.create(
        legal_professional=legal_professional,
        previous_professional_type=previous_type,
        new_professional_type=new_type,
        changed_by=changed_by,
    )
    record_audit_event(
        action="professional.type_changed",
        resource_type="legal_professional",
        resource_id=legal_professional.id,
        organization_id=legal_professional.organization_id,
        actor_id=changed_by.id,
        metadata={"previous_type": previous_type.code, "new_type": new_type.code},
    )
    record_outbox_event(
        event_type="professional.type_changed",
        resource_type="legal_professional",
        resource_id=legal_professional.id,
        organization_id=legal_professional.organization_id,
        actor_id=changed_by.id,
        payload={"previous_type": previous_type.code, "new_type": new_type.code},
    )
    return legal_professional


@transaction.atomic
def set_practice_areas(
    *, legal_professional: LegalProfessional, practice_area_ids: list, primary_id=None
) -> None:
    valid_ids = set(
        PracticeArea.objects.filter(id__in=practice_area_ids, is_active=True).values_list(
            "id", flat=True
        )
    )
    legal_professional.practice_areas.all().delete()
    ProfessionalPracticeArea.objects.bulk_create(
        [
            ProfessionalPracticeArea(
                legal_professional=legal_professional,
                practice_area_id=practice_area_id,
                is_primary=practice_area_id == primary_id,
            )
            for practice_area_id in valid_ids
        ]
    )


def update_preferences(
    *, legal_professional: LegalProfessional, **fields
) -> ProfessionalPreference:
    preference, _ = ProfessionalPreference.objects.get_or_create(
        legal_professional=legal_professional
    )
    allowed_fields = {
        "default_view",
        "dashboard_layout",
        "ai_response_style",
        "default_matter_sort",
        "notification_preferences",
        "calendar_preferences",
        "court_reminder_preferences",
    }
    for field, value in fields.items():
        if field in allowed_fields:
            setattr(preference, field, value)
    preference.save()
    return preference
