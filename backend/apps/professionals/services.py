from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from apps.audit.services import record_audit_event
from apps.common.emails import language_for_user, send_email, term
from apps.common.services import record_outbox_event
from apps.jurisdictions.models import Jurisdiction
from apps.jurisdictions.services import get_language, get_languages, localized_name
from apps.organizations.models import Organization

from .models import (
    DirectoryInquiry,
    LegalProfessional,
    PracticeArea,
    ProfessionalCredential,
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
        "city",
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
    phone: str = "",
    message: str,
    notify: bool = True,
    practice_area: PracticeArea | None = None,
    urgency: str = "",
    known_deadline=None,
    other_parties: list[str] | None = None,
    notice_acknowledged: bool = False,
    matter_jurisdiction=None,
    answers: dict | None = None,
) -> DirectoryInquiry:
    """Booking a consultation requires an account: `requested_by` is always a real,
    authenticated user, and their account email is the only email we trust for contact —
    not whatever a form field claims.

    The structured intake fields are optional so the online-booking path (which captures a
    short note) keeps working; the directory intake form requires the notice acknowledgement."""
    from apps.verification.services import require_verified

    from .intake import resolve_template, validate_answers

    require_verified(legal_professional, "receive consultation requests")
    template = resolve_template(legal_professional.organization.country, practice_area)
    cleaned_answers = validate_answers(template, answers) if template is not None else {}
    inquiry = DirectoryInquiry.objects.create(
        legal_professional=legal_professional,
        organization=legal_professional.organization,
        requested_by=requested_by,
        matter_jurisdiction=matter_jurisdiction,
        intake_template=template if cleaned_answers else None,
        intake_template_version=template.version if cleaned_answers and template else None,
        intake_answers=cleaned_answers,
        name=name,
        email=requested_by.email,
        phone=phone,
        message=message,
        practice_area=practice_area,
        urgency=urgency,
        known_deadline=known_deadline,
        other_parties=_clean_party_names(other_parties),
        notice_acknowledged_at=timezone.now() if notice_acknowledged else None,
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
    from apps.notifications.services import notify_users

    notify_users(
        user_ids=[legal_professional.user_id],
        organization_id=legal_professional.organization_id,
        kind="INQUIRY_RECEIVED",
        params={"name": name, "urgent": urgency == DirectoryInquiry.Urgency.URGENT},
        title=f"New consultation request from {name}",
        body=(practice_area.display_name if practice_area else "")[:500],
        link="/settings",
        resource_type="directory_inquiry",
        resource_id=inquiry.id,
    )
    language = language_for_user(legal_professional.user)
    details = "".join(
        f"{term(label, language)}: {value}\n"
        for label, value in (
            ("label.area", localized_name(practice_area, language) if practice_area else ""),
            ("label.urgency", term(f"urgency.{urgency}", language) if urgency else ""),
            ("label.deadline", known_deadline or ""),
        )
        if value
    )
    send_email(
        key="inquiry.received",
        user=legal_professional.user,
        language=language,
        urgent=term("urgent_prefix", language)
        if urgency == DirectoryInquiry.Urgency.URGENT
        else "",
        name=name,
        contact=f"{requested_by.email}{', ' + phone if phone else ''}",
        details=details,
        message=message,
    )
    return inquiry


def _clean_party_names(names: list[str] | None) -> list[str]:
    from .conflicts import MAX_NAMES

    cleaned: list[str] = []
    for raw in names or []:
        name = " ".join(str(raw).split())[:255]
        if name and name.casefold() not in {existing.casefold() for existing in cleaned}:
            cleaned.append(name)
    return cleaned[:MAX_NAMES]


class ConflictsFoundError(ValidationError):
    """Raised when accepting an inquiry with unreviewed possible conflicts."""

    def __init__(self, hits):
        super().__init__("Possible conflicts of interest need review before accepting.")
        self.hits = hits


def _lock_open_inquiry(inquiry: DirectoryInquiry) -> DirectoryInquiry:
    """Re-reads the inquiry under a row lock so two concurrent decisions serialize."""
    locked = (
        DirectoryInquiry.objects.select_for_update()
        .select_related("organization", "requested_by")
        .get(pk=inquiry.pk)
    )
    if locked.status == DirectoryInquiry.Status.ACCEPTED or locked.client_id:
        raise ValidationError("This inquiry has already been accepted.")
    if locked.status == DirectoryInquiry.Status.DECLINED:
        raise ValidationError("This inquiry has already been declined.")
    return locked


@transaction.atomic
def accept_directory_inquiry(
    *, inquiry: DirectoryInquiry, accepted_by, conflicts_reviewed: bool = False
):
    """Turns a directory inquiry into a real client in one step: creates the Client record
    and grants portal access directly to the account the prospect already created when
    they booked the consultation — no separate invite-and-accept round trip.

    Idempotent per person: if the requesting account is already a portal user of one of this
    firm's clients (an earlier inquiry, or an invitation), that client is reused instead of
    creating a duplicate record.

    Runs the conflict screen first: possible conflicts block acceptance until the caller
    confirms a human reviewed them (`conflicts_reviewed=True`), which is recorded."""
    from apps.clients.models import Client
    from apps.clients.services import create_client, grant_portal_access

    from .conflicts import blocking_hits, screen_inquiry

    inquiry = _lock_open_inquiry(inquiry)
    if inquiry.legal_professional_id is not None:
        from apps.verification.services import require_verified

        require_verified(inquiry.legal_professional, "take on new clients")
    if inquiry.requested_by is None:
        raise ValidationError("This inquiry has no linked account to grant portal access to.")
    conflicts = blocking_hits(screen_inquiry(inquiry))
    if conflicts and not conflicts_reviewed:
        raise ConflictsFoundError([hit.as_dict() for hit in conflicts])

    client = (
        Client.objects.filter(
            organization=inquiry.organization, portal_accesses__user=inquiry.requested_by
        )
        .order_by("created_at")
        .first()
    )
    reused = client is not None
    if client is None:
        client = create_client(
            organization=inquiry.organization,
            created_by=accepted_by,
            display_name=inquiry.name,
            primary_email=inquiry.requested_by.email,
            primary_phone=inquiry.phone,
        )
    grant_portal_access(client=client, user=inquiry.requested_by, granted_by=accepted_by)
    inquiry.client = client
    inquiry.status = DirectoryInquiry.Status.ACCEPTED
    inquiry.decided_at = timezone.now()
    inquiry.decided_by = accepted_by
    inquiry.conflicts_reviewed_by = accepted_by if conflicts else None
    inquiry.save(
        update_fields=["client", "status", "decided_at", "decided_by", "conflicts_reviewed_by"]
    )
    record_audit_event(
        action="professional.directory_inquiry_accepted",
        resource_type="directory_inquiry",
        resource_id=inquiry.id,
        organization_id=inquiry.organization_id,
        actor_id=accepted_by.id,
        metadata={
            "client_id": str(client.id),
            "reused_existing_client": reused,
            "conflicts_reviewed": [
                {"name": hit.matched_name, "source": hit.source} for hit in conflicts
            ],
        },
    )
    from apps.notifications.services import notify_users

    notify_users(
        user_ids=[inquiry.requested_by_id],
        organization_id=inquiry.organization_id,
        kind="INQUIRY_ACCEPTED",
        params={"firm": inquiry.organization.name},
        title=f"{inquiry.organization.name} accepted your consultation request",
        link="/portal",
        resource_type="directory_inquiry",
        resource_id=inquiry.id,
    )
    if not reused:
        send_email(
            key="inquiry.accepted", user=inquiry.requested_by, firm=inquiry.organization.name
        )
    return client


@transaction.atomic
def decline_directory_inquiry(*, inquiry: DirectoryInquiry, declined_by, reason: str = ""):
    """Closes an inquiry without creating a client. The prospect gets a neutral notice; the
    firm's internal reason is kept in the audit trail only, never sent to the prospect."""
    inquiry = _lock_open_inquiry(inquiry)
    inquiry.status = DirectoryInquiry.Status.DECLINED
    inquiry.decided_at = timezone.now()
    inquiry.decided_by = declined_by
    inquiry.save(update_fields=["status", "decided_at", "decided_by"])
    record_audit_event(
        action="professional.directory_inquiry_declined",
        resource_type="directory_inquiry",
        resource_id=inquiry.id,
        organization_id=inquiry.organization_id,
        actor_id=declined_by.id,
        metadata={"reason": reason[:500]} if reason else {},
    )
    from apps.notifications.services import notify_users

    notify_users(
        user_ids=[inquiry.requested_by_id],
        organization_id=inquiry.organization_id,
        kind="INQUIRY_DECLINED",
        params={"firm": inquiry.organization.name},
        title=f"{inquiry.organization.name} can't take on your request",
        link="/directory",
        resource_type="directory_inquiry",
        resource_id=inquiry.id,
    )
    send_email(
        key="inquiry.declined",
        recipient=inquiry.email,
        language=language_for_user(inquiry.requested_by),
        firm=inquiry.organization.name,
    )
    return inquiry


def verified_credentials_q(prefix: str = "") -> models.Q:
    """Licences that count right now: VERIFIED, unexpired, and held by a lawyer whose whole
    verification (ID, account security, monitoring) is in order. `prefix` is the lookup path
    to the credential model. Directory, matching and "licensed in" filters all go through it."""
    today = timezone.localdate()
    return (
        models.Q(**{f"{prefix}status": ProfessionalCredential.Status.VERIFIED})
        & models.Q(
            **{
                f"{prefix}legal_professional__verification_status": (
                    LegalProfessional.VerificationStatus.VERIFIED
                )
            }
        )
        & (
            models.Q(**{f"{prefix}expires_at__isnull": True})
            | models.Q(**{f"{prefix}expires_at__gte": today})
        )
    )


def submit_credential(*, legal_professional: LegalProfessional, submitted_by, **fields):
    """Professionals can only *claim* a credential; it always starts PENDING."""
    credential = ProfessionalCredential.objects.create(
        legal_professional=legal_professional,
        status=ProfessionalCredential.Status.PENDING,
        **fields,
    )
    record_audit_event(
        action="professional.credential_submitted",
        resource_type="professional_credential",
        resource_id=credential.id,
        organization_id=legal_professional.organization_id,
        actor_id=submitted_by.id,
    )
    from apps.verification.services import screen_new_credential

    screen_new_credential(credential)
    return credential


def delete_credential(*, credential: ProfessionalCredential, deleted_by) -> None:
    record_audit_event(
        action="professional.credential_deleted",
        resource_type="professional_credential",
        resource_id=credential.id,
        organization_id=credential.legal_professional.organization_id,
        actor_id=deleted_by.id,
        metadata={"status": credential.status},
    )
    profile = credential.legal_professional
    credential.delete()
    from apps.verification.services import refresh_verification

    refresh_verification(profile)


@transaction.atomic
def review_credential(*, credential: ProfessionalCredential, reviewer, approve: bool, note=""):
    """Quick staff decision: "I found this licence, active, in the official register" or "I
    did not". Records a CredentialCheck like the detailed form does, so every approval names
    its source. Not reachable from any tenant API."""
    from apps.staff.roles import can_review_verifications
    from apps.verification import rules
    from apps.verification.models import CredentialCheck
    from apps.verification.services import record_credential_check

    if not can_review_verifications(reviewer):
        raise ValidationError("Only platform staff can review credentials.")
    rule = rules.rule_for(credential.jurisdiction)
    record_credential_check(
        credential=credential,
        reviewer=reviewer,
        method=CredentialCheck.Method.REGISTRY_SEARCH,
        outcome=CredentialCheck.Outcome.CONFIRMED if approve else CredentialCheck.Outcome.NOT_FOUND,
        practicing_status=(
            ProfessionalCredential.PracticingStatus.ACTIVE
            if approve
            else ProfessionalCredential.PracticingStatus.UNKNOWN
        ),
        name_matches=approve,
        authority=(rule.registry_name if rule and rule.registry_name else "")
        or credential.issuing_authority
        or "Issuing authority",
        source_reference=note or (rule.registry_url if rule else "") or "Checked by staff",
    )
    credential.refresh_from_db()
    return credential


# --- offices, service areas, public firm profile ----------------------------------------------

MAX_OFFICES = 50
MAX_SERVICE_AREAS = 30


@transaction.atomic
def save_office(*, organization, actor, office=None, **fields):
    """Create or update a firm office. Only one office is primary at a time."""
    from .models import Office

    city = fields.get("city", office.city if office else None)
    if city is None or not city.is_active:
        raise ValidationError("Choose a city for this office.")
    if office is None:
        if Office.objects.filter(organization=organization).count() >= MAX_OFFICES:
            raise ValidationError("Office limit reached.")
        office = Office(organization=organization)
    for field in (
        "name",
        "city",
        "address",
        "postal_code",
        "phone",
        "offers_in_person",
        "is_public",
    ):
        if field in fields:
            setattr(office, field, fields[field])
    is_first = not Office.objects.filter(organization=organization).exclude(pk=office.pk).exists()
    office.is_primary = bool(fields.get("is_primary", office.is_primary)) or is_first
    office.save()
    if office.is_primary:
        Office.objects.filter(organization=organization, is_primary=True).exclude(
            pk=office.pk
        ).update(is_primary=False)
    record_audit_event(
        action="professional.office_saved",
        resource_type="office",
        resource_id=office.id,
        organization_id=organization.id,
        actor_id=actor.id,
    )
    return office


@transaction.atomic
def delete_office(*, office, actor) -> None:
    from .models import Office

    organization_id, was_primary = office.organization_id, office.is_primary
    record_audit_event(
        action="professional.office_deleted",
        resource_type="office",
        resource_id=office.id,
        organization_id=organization_id,
        actor_id=actor.id,
    )
    office.delete()
    if was_primary:
        replacement = Office.objects.filter(organization_id=organization_id).first()
        if replacement:
            Office.objects.filter(pk=replacement.pk).update(is_primary=True)


def set_professional_offices(*, legal_professional: LegalProfessional, office_ids: list) -> None:
    from .models import Office

    offices = list(
        Office.objects.filter(organization_id=legal_professional.organization_id, id__in=office_ids)
    )
    if len(offices) != len(set(map(str, office_ids))):
        raise ValidationError("Choose offices of your own organization.")
    legal_professional.offices.set(offices)


def add_service_area(*, legal_professional: LegalProfessional, actor, country, division=None,
                     city=None, remote: bool = False):  # fmt: skip
    """Where the professional offers services — never a statement about licensing."""
    from apps.jurisdictions.geography import division_ancestor_ids

    from .models import ServiceArea

    if division is not None and division.country_id != country.code:
        raise ValidationError("The region is not in the chosen country.")
    if city is not None:
        if city.country_id != country.code:
            raise ValidationError("The city is not in the chosen country.")
        if division is not None and division.id not in division_ancestor_ids(city.division):
            raise ValidationError("The city is not in the chosen region.")
    existing = legal_professional.service_areas
    if existing.count() >= MAX_SERVICE_AREAS:
        raise ValidationError("Service area limit reached.")
    if existing.filter(country=country, division=division, city=city).exists():
        raise ValidationError("This service area is already listed.")
    area = ServiceArea.objects.create(
        legal_professional=legal_professional,
        country=country,
        division=division,
        city=city,
        remote=remote,
    )
    record_audit_event(
        action="professional.service_area_added",
        resource_type="service_area",
        resource_id=area.id,
        organization_id=legal_professional.organization_id,
        actor_id=actor.id,
    )
    return area


def update_firm_public_profile(*, organization, actor, **fields):
    changed = []
    for field in ("public_description", "website"):
        if field in fields:
            setattr(organization, field, (fields[field] or "").strip())
            changed.append(field)
    if changed:
        organization.save(update_fields=[*changed, "updated_at"])
        record_audit_event(
            action="organization.public_profile_updated",
            resource_type="organization",
            resource_id=organization.id,
            organization_id=organization.id,
            actor_id=actor.id,
        )
    return organization


# --- country-aware legal services -------------------------------------------------------------


def area_terminology() -> dict:
    """{(country_code, practice_area_id): {"is_available": bool, "local_names": {...}}}.
    Small reference table; load once per request and pass through serializer context."""
    from .models import PracticeAreaCountry

    return {
        (row.country_id, row.practice_area_id): {
            "is_available": row.is_available,
            "local_names": row.local_names or {},
        }
        for row in PracticeAreaCountry.objects.all()
    }


def area_name(area, *, language: str, country_code: str | None, terminology: dict) -> str:
    """Country's local term in the reader's language → generic translation → English."""
    from apps.jurisdictions.services import localized_name

    if country_code:
        local = terminology.get((country_code, area.id), {}).get("local_names", {})
        if local.get(language):
            return local[language]
    return localized_name(area, language)


def unavailable_area_ids(country_code: str, terminology: dict) -> list:
    return [
        area_id
        for (code, area_id), row in terminology.items()
        if code == country_code and not row["is_available"]
    ]
