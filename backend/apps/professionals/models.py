import uuid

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
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=64, unique=True)
    display_name = models.CharField(max_length=128)
    translations = models.JSONField(default=dict, blank=True)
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
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    legal_professional = models.ForeignKey(
        LegalProfessional, on_delete=models.CASCADE, related_name="credentials"
    )
    credential_type = models.CharField(max_length=64)
    jurisdiction_label = models.CharField(max_length=128, blank=True)
    identifier = models.CharField(max_length=128, blank=True)
    issued_at = models.DateField(null=True, blank=True)
    expires_at = models.DateField(null=True, blank=True)
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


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
    # Set once the firm accepts the inquiry: a real Client record with portal access
    # granted to `requested_by`, no separate invite-accept round trip needed.
    client = models.ForeignKey(
        "clients.Client", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["organization", "created_at"])]
