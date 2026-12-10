import uuid
from typing import Any

from django.conf import settings
from django.db import models

from apps.organizations.models import Organization


class ProfessionalType(models.Model):
    """Reference data describing work specialization; never an authorization grant."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=64, unique=True)
    display_name = models.CharField(max_length=128)
    category = models.CharField(max_length=32, default="ATTORNEY")
    description = models.TextField(blank=True)
    translations = models.JSONField(
        default=dict, blank=True, help_text='Localized names, e.g. {"fr": "Avocat pénaliste"}.'
    )
    # Country specificity: a type with neither list set is universal. Otherwise it's offered in
    # the listed countries and in any country whose legal system is listed (e.g. Notary for
    # civil-law countries, Solicitor/Barrister for split-profession common-law countries).
    legal_systems = models.ManyToManyField(
        "jurisdictions.LegalSystem", blank=True, related_name="professional_types"
    )
    countries = models.ManyToManyField(
        "jurisdictions.Country", blank=True, related_name="professional_types"
    )
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "display_name"]

    def __str__(self) -> str:
        return self.display_name


class PracticeArea(models.Model):
    """The single legal-services taxonomy: the directory filter, intake, professional profiles
    and the public Legal Services pages all read from this table — no hard-coded lists.

    Guide content is general, jurisdiction-neutral information (never advice). `guide_translations`
    holds per-language overrides: {"fr": {"summary": ..., "typical_matters": [...], ...}}."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=64, unique=True)
    display_name = models.CharField(max_length=128)
    translations = models.JSONField(default=dict, blank=True)
    summary = models.TextField(blank=True)
    typical_matters = models.JSONField(default=list, blank=True)
    preparation_checklist = models.JSONField(default=list, blank=True)
    guide_translations = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "display_name"]

    def __str__(self) -> str:
        return self.display_name


class LegalProfessional(models.Model):
    """One profile per (organization, user); profession-aware personalization only."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="legal_professionals"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="legal_professional_profiles",
    )
    professional_type = models.ForeignKey(
        ProfessionalType, on_delete=models.PROTECT, related_name="legal_professionals"
    )
    display_title = models.CharField(max_length=128, blank=True)
    bio = models.TextField(blank=True)
    years_of_experience = models.PositiveSmallIntegerField(null=True, blank=True)
    preferred_language = models.CharField(max_length=16, default="en")
    spoken_languages = models.ManyToManyField(
        "jurisdictions.Language",
        blank=True,
        related_name="legal_professionals",
        help_text="Languages this professional can serve clients in (directory filter).",
    )
    timezone = models.CharField(max_length=64, default="America/New_York")
    default_jurisdiction = models.ForeignKey(
        "jurisdictions.Jurisdiction",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    onboarding_completed = models.BooleanField(default=False)
    is_public_listed = models.BooleanField(
        default=False, help_text="Opt-in: show this profile in the public lawyer directory."
    )
    public_location = models.CharField(max_length=128, blank=True)
    # Stable place for search (public_location stays as the display text). A place, never a
    # licence: eligibility comes from verified credentials only.
    city = models.ForeignKey(
        "jurisdictions.City",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    # Firm offices this professional works from (one firm, many offices, no duplicated records).
    offices: "models.ManyToManyField[Office, Any]" = models.ManyToManyField(
        "Office", blank=True, related_name="professionals"
    )

    class VerificationStatus(models.TextChoices):
        PENDING = "PENDING", "Pending verification"
        UNDER_REVIEW = "UNDER_REVIEW", "Under review"
        VERIFIED = "VERIFIED", "Verified"
        SUSPENDED = "SUSPENDED", "Restricted or suspended"
        REJECTED = "REJECTED", "Rejected"

    # Worked out by apps.verification.services.refresh_verification from identity, licence,
    # account-security and monitoring checks. Never set it by hand: it gates the directory,
    # matching, consultation requests, bookings and invoicing.
    verification_status = models.CharField(
        max_length=16, choices=VerificationStatus.choices, default=VerificationStatus.PENDING
    )
    verified_since = models.DateTimeField(null=True, blank=True)
    verification_checked_at = models.DateTimeField(null=True, blank=True)
    # Lets a lawyer who was verified before a new requirement existed keep their status while
    # they complete it. Past this date the missing step suspends them like anyone else.
    verification_grace_until = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "user"], name="unique_legal_professional_per_organization"
            )
        ]
        indexes = [models.Index(fields=["organization", "professional_type"])]

    def __str__(self) -> str:
        return f"{self.user_id} @ {self.organization_id}"


class ProfessionalPracticeArea(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    legal_professional = models.ForeignKey(
        LegalProfessional, on_delete=models.CASCADE, related_name="practice_areas"
    )
    practice_area = models.ForeignKey(
        PracticeArea, on_delete=models.PROTECT, related_name="professional_links"
    )
    is_primary = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["legal_professional", "practice_area"],
                name="unique_professional_practice_area",
            )
        ]


class ProfessionalPreference(models.Model):
    legal_professional = models.OneToOneField(
        LegalProfessional, on_delete=models.CASCADE, related_name="preference"
    )
    default_view = models.CharField(max_length=64, blank=True)
    dashboard_layout = models.CharField(max_length=64, blank=True)
    ai_response_style = models.CharField(max_length=64, blank=True)
    default_matter_sort = models.CharField(max_length=64, blank=True)
    notification_preferences = models.JSONField(default=dict, blank=True)
    calendar_preferences = models.JSONField(default=dict, blank=True)
    court_reminder_preferences = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class ProfessionalCredential(models.Model):
    """A licence/bar admission the professional *claims*; only platform staff can verify it.

    Selecting a professional type never implies a licence: the public directory shows a
    "verified" signal only for a VERIFIED, unexpired credential (see `services.verified_q`)."""

    class CredentialType(models.TextChoices):
        BAR_ADMISSION = "BAR_ADMISSION", "Bar admission"
        PRACTICE_LICENSE = "PRACTICE_LICENSE", "Practice licence"
        NOTARY_COMMISSION = "NOTARY_COMMISSION", "Notary commission"
        CERTIFICATION = "CERTIFICATION", "Specialist certification"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending review"
        VERIFIED = "VERIFIED", "Verified"
        REJECTED = "REJECTED", "Rejected"
        SUSPENDED = "SUSPENDED", "Suspended"

    class PracticingStatus(models.TextChoices):
        UNKNOWN = "UNKNOWN", "Not checked yet"
        ACTIVE = "ACTIVE", "Active, may practise"
        INACTIVE = "INACTIVE", "Inactive or retired"
        RESTRICTED = "RESTRICTED", "Practising with restrictions"
        SUSPENDED = "SUSPENDED", "Suspended"
        STRUCK_OFF = "STRUCK_OFF", "Struck off or disbarred"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    legal_professional = models.ForeignKey(
        LegalProfessional, on_delete=models.CASCADE, related_name="credentials"
    )
    credential_type = models.CharField(
        max_length=64, choices=CredentialType.choices, default=CredentialType.BAR_ADMISSION
    )
    jurisdiction = models.ForeignKey(
        "jurisdictions.Jurisdiction",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        help_text="Where the credential authorizes practice, when it maps to a catalog entry.",
    )
    jurisdiction_label = models.CharField(max_length=128, blank=True)
    issuing_authority = models.CharField(max_length=255, blank=True)
    identifier = models.CharField(max_length=128, blank=True)
    issued_at = models.DateField(null=True, blank=True)
    expires_at = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    # Kept for backward compatibility with existing readers; always mirrors `status`.
    is_verified = models.BooleanField(default=False, editable=False)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    review_note = models.CharField(max_length=500, blank=True)
    # What the official register said at the last check (apps.verification.CredentialCheck).
    practicing_status = models.CharField(
        max_length=16, choices=PracticingStatus.choices, default=PracticingStatus.UNKNOWN
    )
    last_checked_at = models.DateTimeField(null=True, blank=True)
    next_check_due = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["status", "next_check_due"]),
        ]

    def save(self, *args, **kwargs):
        self.is_verified = self.status == self.Status.VERIFIED
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "status" in update_fields:
            kwargs["update_fields"] = {*update_fields, "is_verified"}
        super().save(*args, **kwargs)


class ProfessionalProfileHistory(models.Model):
    """Audits professional-type changes; never a source of authorization."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    legal_professional = models.ForeignKey(
        LegalProfessional, on_delete=models.CASCADE, related_name="type_history"
    )
    previous_professional_type = models.ForeignKey(
        ProfessionalType, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    new_professional_type = models.ForeignKey(
        ProfessionalType, on_delete=models.PROTECT, related_name="+"
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-changed_at"]


class DirectoryInquiry(models.Model):
    """A prospective client's contact request from the public lawyer directory."""

    class Status(models.TextChoices):
        NEW = "NEW", "New"
        ACCEPTED = "ACCEPTED", "Accepted as client"
        DECLINED = "DECLINED", "Declined"

    class Urgency(models.TextChoices):
        ROUTINE = "ROUTINE", "No set deadline"
        SOON = "SOON", "Within a few weeks"
        URGENT = "URGENT", "Urgent (days)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    legal_professional = models.ForeignKey(
        LegalProfessional, on_delete=models.CASCADE, related_name="directory_inquiries"
    )
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="directory_inquiries"
    )
    # Booking a consultation requires an account (anti-spam, real contact, future booking
    # history); null=True only to tolerate any pre-existing anonymous rows from before this
    # requirement existed.
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="directory_inquiries_sent",
    )
    name = models.CharField(max_length=255)
    email = models.EmailField()
    phone = models.CharField(max_length=32, blank=True)
    message = models.TextField()
    # Structured intake (all optional for rows created before intake existed, and for the
    # online-booking path, which captures only a short note).
    practice_area = models.ForeignKey(
        PracticeArea, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    urgency = models.CharField(max_length=16, choices=Urgency.choices, blank=True)
    known_deadline = models.DateField(
        null=True, blank=True, help_text="A date the prospect says something is due."
    )
    other_parties = models.JSONField(
        default=list,
        blank=True,
        help_text="Names of other people/organizations involved; used for conflict checks.",
    )
    notice_acknowledged_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the prospect acknowledged the confidentiality/no-relationship notice.",
    )
    # The jurisdiction whose law governs the matter, as the prospect understands it. Separate
    # from where they live or searched; used for routing and template choice only.
    matter_jurisdiction = models.ForeignKey(
        "jurisdictions.Jurisdiction",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    intake_template = models.ForeignKey(
        "IntakeTemplate", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    intake_template_version = models.PositiveIntegerField(null=True, blank=True)
    intake_answers = models.JSONField(default=dict, blank=True)
    # Latest AI triage suggestion (apps/ai/triage.py); advisory only, never acted on automatically.
    ai_triage = models.JSONField(default=dict, blank=True)
    conflicts_reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    # Set once the firm accepts the inquiry: a real Client record with portal access
    # granted to `requested_by`, no separate invite-accept round trip needed.
    client = models.ForeignKey(
        "clients.Client", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.NEW)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "created_at"]),
            models.Index(fields=["organization", "status"]),
        ]


class Office(models.Model):
    """A physical location of a firm. Offices belong to the organization, so a firm with
    several offices — and lawyers working from several of them — is never duplicated."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="offices")
    name = models.CharField(max_length=128, blank=True)
    city = models.ForeignKey("jurisdictions.City", on_delete=models.PROTECT, related_name="+")
    address = models.CharField(max_length=255, blank=True)
    postal_code = models.CharField(max_length=16, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    is_primary = models.BooleanField(default=False)
    offers_in_person = models.BooleanField(default=True)
    is_public = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_primary", "name", "created_at"]
        indexes = [models.Index(fields=["organization"]), models.Index(fields=["city"])]

    def __str__(self) -> str:
        return self.name or f"{self.organization} — {self.city}"


class ServiceArea(models.Model):
    """Where a professional *offers services* — separate from where their offices are and from
    where they are licensed. Country-wide when both division and city are empty."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    legal_professional = models.ForeignKey(
        LegalProfessional, on_delete=models.CASCADE, related_name="service_areas"
    )
    country = models.ForeignKey("jurisdictions.Country", on_delete=models.CASCADE, related_name="+")
    division = models.ForeignKey(
        "jurisdictions.AdministrativeDivision",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="+",
    )
    city = models.ForeignKey(
        "jurisdictions.City", on_delete=models.CASCADE, null=True, blank=True, related_name="+"
    )
    remote = models.BooleanField(
        default=False, help_text="Serves this area by video/phone, without a local office."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["country", "division"])]


class PracticeAreaCountry(models.Model):
    """Country-specific availability and terminology for the single global taxonomy.

    Opt-out: an area without a row is available in every country under its generic name.
    `local_names` ({"fr": "Droit foncier", "en": "Land law"}) override the name shown in that
    country, per language. Codes never change, so filters and saved searches keep working."""

    practice_area = models.ForeignKey(
        PracticeArea, on_delete=models.CASCADE, related_name="country_settings"
    )
    country = models.ForeignKey(
        "jurisdictions.Country", on_delete=models.CASCADE, related_name="practice_area_settings"
    )
    is_available = models.BooleanField(default=True)
    local_names = models.JSONField(default=dict, blank=True)
    note = models.CharField(
        max_length=255, blank=True, help_text="Internal: why this differs (e.g. OHADA scope)."
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["practice_area", "country"], name="unique_practice_area_country"
            )
        ]
        indexes = [models.Index(fields=["country", "is_available"])]


class MatchingWeights(models.Model):
    """Ranking weights for lawyer matching (layer B), per country, with one global row (no
    country) as the fallback; built-in defaults apply when neither exists.

    Only *ranking* is configurable. Eligibility (verified licence covering the matter's
    jurisdiction, practice area, conflicts, country open) is a legal safety rule and stays in
    code, so no setting here can put an ineligible professional in front of a client."""

    DEFAULTS: dict[str, float] = {
        "practice_area_primary": 3,
        "practice_area": 2,
        "speaks_language": 2,
        "same_city": 2,
        "nearby": 1,
        "serves_area": 1,
        "online_booking": 1,
        "virtual_available": 0.5,
        "experience_per_decade": 1,
        "experience_cap_years": 20,
        "ai_shortlist": 10,
    }

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    country = models.OneToOneField(
        "jurisdictions.Country",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="+",
        help_text="Leave empty for the global default.",
    )
    practice_area_primary = models.FloatField(default=3, help_text="Main practice area matches.")
    practice_area = models.FloatField(default=2, help_text="Secondary practice area matches.")
    speaks_language = models.FloatField(default=2)
    same_city = models.FloatField(default=2)
    nearby = models.FloatField(default=1, help_text="Same region/state as the client's city.")
    serves_area = models.FloatField(default=1, help_text="Declared service area covers the city.")
    online_booking = models.FloatField(default=1)
    virtual_available = models.FloatField(default=0.5)
    experience_per_decade = models.FloatField(default=1)
    experience_cap_years = models.PositiveSmallIntegerField(default=20)
    ai_shortlist = models.PositiveSmallIntegerField(
        default=10, help_text="How many top candidates Claude may re-order; 0 turns AI off."
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "matching weights"

    def __str__(self) -> str:
        return f"Matching weights ({self.country_id or 'global'})"

    def clean(self):
        from django.core.exceptions import ValidationError

        limits = {"experience_cap_years": 50, "ai_shortlist": 25}
        errors = {}
        for name in self.DEFAULTS:
            value, limit = getattr(self, name), limits.get(name, 10)
            if value is None or not 0 <= value <= limit:
                errors[name] = f"Must be between 0 and {limit}."
        if (
            self.country_id is None
            and MatchingWeights.objects.filter(country__isnull=True).exclude(pk=self.pk).exists()
        ):
            errors["country"] = "A global default already exists; edit it instead."
        if errors:
            raise ValidationError(errors)

    def as_dict(self) -> dict[str, float]:
        return {name: getattr(self, name) for name in self.DEFAULTS}


class MatchRequest(models.Model):
    """Audit record of one matching run. Data-minimised: the client's description is never
    stored (only its length); exclusions are kept as counts per reason code."""

    class Method(models.TextChoices):
        DETERMINISTIC = "DETERMINISTIC", "Deterministic ranking"
        AI_RERANK = "AI_RERANK", "AI re-ranking of eligible candidates"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    country = models.ForeignKey("jurisdictions.Country", on_delete=models.PROTECT, related_name="+")
    matter_jurisdiction = models.ForeignKey(
        "jurisdictions.Jurisdiction", on_delete=models.PROTECT, related_name="+"
    )
    city = models.ForeignKey(
        "jurisdictions.City", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    practice_area = models.ForeignKey(
        PracticeArea, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    practice_area_was_suggested = models.BooleanField(default=False)
    language = models.CharField(max_length=8, blank=True)
    consultation = models.CharField(max_length=16, blank=True)
    description_chars = models.PositiveIntegerField(default=0)
    other_parties_count = models.PositiveSmallIntegerField(default=0)
    candidates_considered = models.PositiveIntegerField(default=0)
    exclusions = models.JSONField(default=dict, blank=True)
    method = models.CharField(max_length=16, choices=Method.choices, default=Method.DETERMINISTIC)
    model = models.CharField(max_length=64, blank=True)
    weights = models.JSONField(
        default=dict, blank=True, help_text="Ranking weights in force for this request."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class MatchResult(models.Model):
    request = models.ForeignKey(MatchRequest, on_delete=models.CASCADE, related_name="results")
    legal_professional = models.ForeignKey(
        LegalProfessional, on_delete=models.CASCADE, related_name="+"
    )
    rank = models.PositiveSmallIntegerField()
    score = models.DecimalField(max_digits=6, decimal_places=2)
    reasons = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["rank"]
        constraints = [
            models.UniqueConstraint(
                fields=["request", "legal_professional"], name="unique_match_row"
            )
        ]


class IntakeTemplate(models.Model):
    """Extra intake questions for a (country, practice area). The most specific active template
    wins: country+area → area only → country only. Questions (JSON):

        [{"id": "marriage_type", "type": "select", "required": true,
          "label": {"en": "...", "fr": "..."}, "help": {...},
          "options": [{"value": "civil", "label": {"en": "...", "fr": "..."}}],
          "show_if": {"question": "married", "equals": true}}]

    Types: text, textarea, select, boolean, date, number. Questions describe the client's
    situation only — they never state legal rules — and every template must be reviewed by a
    qualified professional for its country before `reviewed` is set."""

    QUESTION_TYPES = ("text", "textarea", "select", "boolean", "date", "number")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=128)
    country = models.ForeignKey(
        "jurisdictions.Country", on_delete=models.CASCADE, null=True, blank=True, related_name="+"
    )
    practice_area = models.ForeignKey(
        PracticeArea,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="intake_templates",
    )
    version = models.PositiveIntegerField(default=1)
    questions = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    reviewed = models.BooleanField(
        default=False, help_text="Content reviewed by a qualified professional for this country."
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.CharField(max_length=500, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["country", "practice_area", "-version"]
        indexes = [models.Index(fields=["country", "practice_area", "is_active"])]

    def __str__(self) -> str:
        return f"{self.name} v{self.version}"

    def clean(self):
        from django.core.exceptions import ValidationError

        from .intake import validate_questions

        if self.country_id is None and self.practice_area_id is None:
            raise ValidationError("Choose a country, a practice area, or both.")
        validate_questions(self.questions)

    def save(self, *args, **kwargs) -> None:
        # A review covers the exact questions that were read: changing them (or the target)
        # withdraws it, so edited content can't keep a "reviewed" flag it never earned.
        if not self._state.adding and self.reviewed:
            previous = (
                IntakeTemplate.objects.filter(pk=self.pk)
                .values("questions", "country_id", "practice_area_id")
                .first()
            )
            if previous and (
                previous["questions"] != self.questions
                or previous["country_id"] != self.country_id
                or previous["practice_area_id"] != self.practice_area_id
            ):
                self.reviewed, self.reviewed_by, self.reviewed_at = False, None, None
        super().save(*args, **kwargs)
