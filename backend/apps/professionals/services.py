from django.core.exceptions import ValidationError
from django.db import models, transaction

from apps.audit.services import record_audit_event
from apps.common.services import dispatch_email, record_outbox_event
from apps.jurisdictions.models import Jurisdiction
from apps.jurisdictions.services import get_language, get_languages
from apps.organizations.models import Organization

from .models import (
    DirectoryInquiry,
    LegalProfessional,
    PracticeArea,
    ProfessionalPracticeArea,
    ProfessionalPreference,
    ProfessionalProfileHistory,
    ProfessionalType,
)


def professional_types_for_country(country):
    """Universal types plus those tied to this country or its legal system."""
    types = ProfessionalType.objects.filter(is_active=True)
    if country is None:
        return types
    universal = models.Q(legal_systems__isnull=True, countries__isnull=True)
    specific = models.Q(countries=country) | models.Q(legal_systems=country.legal_system_id)
    return types.filter(universal | specific).distinct()


@transaction.atomic
def create_legal_professional(
    *,
    organization: Organization,
    user,
    professional_type: ProfessionalType,
    preferred_language: str = "",
    spoken_languages: list[str] | None = None,
) -> LegalProfessional:
    if LegalProfessional.objects.filter(organization=organization, user=user).exists():
        raise ValidationError("A professional profile already exists for this organization.")
    if (
        organization.country_id
        and not professional_types_for_country(organization.country)
        .filter(id=professional_type.id)
        .exists()
    ):
        raise ValidationError("This professional type is not offered in your country.")
    profile = getattr(user, "profile", None)
    language = get_language(preferred_language) or (
        profile.language if profile is not None and profile.language_id else None
    )
    legal_professional = LegalProfessional.objects.create(
        organization=organization,
        user=user,
        professional_type=professional_type,
        preferred_language=language.code if language else "en",
        timezone=profile.timezone if profile is not None else organization.timezone,
        default_jurisdiction=Jurisdiction.objects.filter(
            code=organization.country_id, level=Jurisdiction.Level.NATIONAL
        ).first()
        if organization.country_id
        else None,
    )
    spoken = get_languages(spoken_languages)
    if not spoken and language is not None:
        spoken = [language]
    legal_professional.spoken_languages.set(spoken)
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


def update_profile_fields(*, legal_professional: LegalProfessional, **fields) -> LegalProfessional:
    allowed_fields = {
        "display_title",
        "bio",
        "years_of_experience",
        "public_location",
        "is_public_listed",
        "default_jurisdiction",
    }
    update_fields = []
    if "preferred_language" in fields:
        legal_professional.preferred_language = get_language(fields["preferred_language"]).code
        update_fields.append("preferred_language")
    if "spoken_languages" in fields:
        legal_professional.spoken_languages.set(get_languages(fields["spoken_languages"]))
    for field, value in fields.items():
        if field in allowed_fields:
            setattr(legal_professional, field, value)
            update_fields.append(field)
    if update_fields:
        legal_professional.save(update_fields=[*update_fields, "updated_at"])
    return legal_professional


@transaction.atomic
def create_directory_inquiry(
    *,
    legal_professional: LegalProfessional,
    requested_by,
    name: str,
    phone: str,
    message: str,
    notify: bool = True,
) -> DirectoryInquiry:
    """Booking a consultation requires an account: `requested_by` is always a real,
    authenticated user, and their account email is the only email we trust for contact —
    not whatever a form field claims."""
    inquiry = DirectoryInquiry.objects.create(
        legal_professional=legal_professional,
        organization=legal_professional.organization,
        requested_by=requested_by,
        name=name,
        email=requested_by.email,
        phone=phone,
        message=message,
    )
    record_audit_event(
        action="professional.directory_inquiry_received",
        resource_type="directory_inquiry",
        resource_id=inquiry.id,
        organization_id=legal_professional.organization_id,
        actor_id=requested_by.id,
    )
    record_outbox_event(
        event_type="professional.directory_inquiry_received",
        resource_type="directory_inquiry",
        resource_id=inquiry.id,
        organization_id=legal_professional.organization_id,
        actor_id=requested_by.id,
        payload={"email": requested_by.email},
    )
    if not notify:  # caller (e.g. online booking) sends a richer notification itself
        return inquiry
    dispatch_email(
        recipient=legal_professional.user.email,
        subject=f"New consultation request from {name}",
        body=(
            f"{name} ({requested_by.email}{', ' + phone if phone else ''}) contacted you "
            f"through the JusticeOS directory:\n\n{message}"
        ),
    )
    return inquiry


@transaction.atomic
def accept_directory_inquiry(*, inquiry: DirectoryInquiry, accepted_by):
    """Turns a directory inquiry into a real client in one step: creates the Client record
    and grants portal access directly to the account the prospect already created when
    they booked the consultation — no separate invite-and-accept round trip."""
    from apps.clients.services import create_client, grant_portal_access

    if inquiry.client_id:
        raise ValidationError("This inquiry has already been accepted.")
    if inquiry.requested_by is None:
        raise ValidationError("This inquiry has no linked account to grant portal access to.")

    client = create_client(
        organization=inquiry.organization,
        created_by=accepted_by,
        display_name=inquiry.name,
        primary_email=inquiry.requested_by.email,
        primary_phone=inquiry.phone,
    )
    grant_portal_access(client=client, user=inquiry.requested_by, granted_by=accepted_by)
    inquiry.client = client
    inquiry.save(update_fields=["client"])
    record_audit_event(
        action="professional.directory_inquiry_accepted",
        resource_type="directory_inquiry",
        resource_id=inquiry.id,
        organization_id=inquiry.organization_id,
        actor_id=accepted_by.id,
    )
    dispatch_email(
        recipient=inquiry.requested_by.email,
        subject=f"{inquiry.organization.name} added you as a client on JusticeOS",
        body=(
            f"{inquiry.organization.name} has accepted your consultation request and added "
            "you as a client. Sign in to the client portal to see anything they share with you."
        ),
    )
    return client
