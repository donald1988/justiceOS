"""Platform-managed geographic/legal reference data.

See docs/jurisdictions.md and docs/global-expansion.md.

Everything country-specific lives here as *data*, never as `if country == "FR"` branches in
business code. Opening a new country is an operator action (flip `Country.launch_status` in the
admin once its legal pack, data-region and terminology decisions are signed off), not a deploy.
"""

import uuid

from django.conf import settings
from django.db import models


class LegalSystem(models.Model):
    """Legal tradition (common law, civil law, mixed, ...). Drives defaults, never legal logic."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=32, unique=True)
    display_name = models.CharField(max_length=128)
    description = models.TextField(blank=True)
    translations = models.JSONField(
        default=dict, blank=True, help_text='Localized names, e.g. {"fr": "Droit civil"}.'
    )

    class Meta:
        ordering = ["display_name"]

    def __str__(self) -> str:
        return self.display_name


class Language(models.Model):
    """A language by BCP 47 primary subtag ("en", "fr", "pt"); regional variants come from the
    pairing with a Country (e.g. fr + CM -> "fr-CM" locale)."""

    class Direction(models.TextChoices):
        LTR = "ltr", "Left to right"
        RTL = "rtl", "Right to left"

    code = models.CharField(max_length=8, primary_key=True)
    english_name = models.CharField(max_length=64)
    native_name = models.CharField(max_length=64)
    direction = models.CharField(max_length=3, choices=Direction.choices, default=Direction.LTR)
    is_ui_available = models.BooleanField(
        default=False,
        help_text="True only when the web app ships a reviewed translation for this language.",
    )
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=100)

    class Meta:
        ordering = ["sort_order", "english_name"]

    def __str__(self) -> str:
        return f"{self.english_name} ({self.code})"


class Country(models.Model):
    class LaunchStatus(models.TextChoices):
        # Full product: validated legal pack, terminology, privacy & retention review.
        AVAILABLE = "AVAILABLE", "Available"
        # Workspaces allowed; core practice tools work, jurisdiction-specific legal rules,
        # deadlines and templates are NOT validated yet and the UI says so.
        BETA = "BETA", "Beta"
        # Accounts allowed, workspace creation blocked; users can join the waitlist.
        WAITLIST = "WAITLIST", "Waitlist"

    class Region(models.TextChoices):
        AFRICA = "AFRICA", "Africa"
        AMERICAS = "AMERICAS", "Americas"
        ASIA_PACIFIC = "ASIA_PACIFIC", "Asia-Pacific"
        EUROPE = "EUROPE", "Europe"
        MIDDLE_EAST = "MIDDLE_EAST", "Middle East"

    code = models.CharField(max_length=2, primary_key=True, help_text="ISO 3166-1 alpha-2.")
    english_name = models.CharField(max_length=128)
    native_name = models.CharField(max_length=128, blank=True)
    region = models.CharField(max_length=16, choices=Region.choices)
    legal_system = models.ForeignKey(
        LegalSystem, on_delete=models.PROTECT, related_name="countries"
    )
    official_languages = models.ManyToManyField(Language, related_name="countries")
    default_language = models.ForeignKey(
        Language, on_delete=models.PROTECT, related_name="default_for_countries"
    )
    currency_code = models.CharField(max_length=3, help_text="ISO 4217.")
    calling_code = models.CharField(
        max_length=8, blank=True, help_text='E.164 prefix, e.g. "+237".'
    )
    default_timezone = models.CharField(max_length=64)
    data_region = models.CharField(
        max_length=32,
        default="US",
        help_text="Where this country's workspace data is stored today (see DataRegion policy).",
    )
    launch_status = models.CharField(
        max_length=16, choices=LaunchStatus.choices, default=LaunchStatus.WAITLIST
    )
    supranational_bodies = models.JSONField(
        default=list, blank=True, help_text='Harmonised-law bodies, e.g. ["OHADA", "CEMAC"].'
    )
    professional_title = models.CharField(
        max_length=128, blank=True, help_text='Local term for a lawyer, e.g. "Avocat".'
    )
    bar_authority = models.CharField(
        max_length=255, blank=True, help_text="Who licenses lawyers (bar, law society, ...)."
    )

    # Geographic search configuration (data, not code — see docs/global-discovery-plan.md).
    # `search_levels`: division levels the search UI shows before the city, e.g. ["STATE"] (US),
    # ["DEPARTMENT"] (FR), ["PROVINCE"] (CA), [] (CM: direct city). The full administrative tree
    # (`division_levels`, outermost first) is stored even when the UI skips levels.
    class LicensingScope(models.TextChoices):
        # One admission is valid nationwide (FR, CM, most civil-law countries).
        NATIONAL = "NATIONAL", "National admission"
        # Admission is per state/province; a credential only covers its own jurisdiction
        # (US states, Canadian provinces).
        SUBNATIONAL = "SUBNATIONAL", "State / provincial admission"

    licensing_scope = models.CharField(
        max_length=16, choices=LicensingScope.choices, default=LicensingScope.NATIONAL
    )
    search_levels = models.JSONField(default=list, blank=True)
    division_levels = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=100)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "english_name"]
        verbose_name_plural = "countries"

    def __str__(self) -> str:
        return f"{self.english_name} ({self.code})"

    def clean(self) -> None:
        """Hierarchy configuration is read by search, matching and AI retrieval; a typo here
        would silently empty a search or drop a layer of law, so it is checked on save."""
        from django.core.exceptions import ValidationError

        errors: dict[str, str] = {}
        valid_levels = set(AdministrativeDivision.Level.values)
        levels = self.division_levels
        if not isinstance(levels, list) or not all(isinstance(level, str) for level in levels):
            errors["division_levels"] = "Must be a list of division levels, outermost first."
        elif unknown := sorted(set(levels) - valid_levels):
            errors["division_levels"] = f"Unknown level(s) {unknown}; use {sorted(valid_levels)}."
        elif len(set(levels)) != len(levels):
            errors["division_levels"] = "A level may appear only once."
        search = self.search_levels
        if not isinstance(search, list) or not all(isinstance(level, str) for level in search):
            errors["search_levels"] = "Must be a list of division levels."
        elif "division_levels" not in errors:
            if missing := [level for level in search if level not in levels]:
                errors["search_levels"] = f"{missing} must also be in division levels."
            elif [level for level in levels if level in search] != search:
                errors["search_levels"] = "Keep the same order as division levels."
        bodies = self.supranational_bodies
        if not isinstance(bodies, list) or not all(isinstance(body, str) for body in bodies):
            errors["supranational_bodies"] = 'Must be a list of codes, e.g. ["OHADA"].'
        else:
            known = set(
                Jurisdiction.objects.filter(
                    code__in=bodies, level=Jurisdiction.Level.SUPRANATIONAL
                ).values_list("code", flat=True)
            )
            if unknown_bodies := sorted(set(bodies) - known):
                errors["supranational_bodies"] = (
                    f"{unknown_bodies}: create these as SUPRANATIONAL jurisdictions first."
                )
        if errors:
            raise ValidationError(errors)

    @property
    def allows_workspaces(self) -> bool:
        return self.is_active and self.launch_status in (
            self.LaunchStatus.AVAILABLE,
            self.LaunchStatus.BETA,
        )


class Jurisdiction(models.Model):
    """Adjacency-list hierarchy per docs/jurisdictions.md."""

    class Level(models.TextChoices):
        SUPRANATIONAL = "SUPRANATIONAL", "Supranational"
        NATIONAL = "NATIONAL", "National"
        FEDERAL = "FEDERAL", "Federal"
        STATE = "STATE", "State / province / region"
        LOCAL = "LOCAL", "Local"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=16, unique=True)
    display_name = models.CharField(max_length=128)
    parent = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="children"
    )
    country = models.ForeignKey(
        Country, on_delete=models.PROTECT, null=True, blank=True, related_name="jurisdictions"
    )
    level = models.CharField(max_length=16, choices=Level.choices, default=Level.NATIONAL)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "code"]

    def __str__(self) -> str:
        return self.display_name


class CountryWaitlistEntry(models.Model):
    """Demand signal for countries not open yet; drives which legal pack gets built next."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    country = models.ForeignKey(Country, on_delete=models.CASCADE, related_name="waitlist")
    email = models.EmailField()
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="country_waitlist_entries",
    )
    organization_name = models.CharField(max_length=255, blank=True)
    organization_type = models.CharField(max_length=32, blank=True)
    language = models.ForeignKey(
        Language, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["country", "email"], name="unique_waitlist_per_country")
        ]


class AdministrativeDivision(models.Model):
    """A *place* below country level (state, province, region, department, district...).

    Places are not legal authority: a division only points to a `Jurisdiction` when the two
    coincide (US states, Canadian provinces). Lawyer eligibility is always decided from verified
    credentials, never from where an office is."""

    class Level(models.TextChoices):
        STATE = "STATE", "State"
        PROVINCE = "PROVINCE", "Province / territory"
        REGION = "REGION", "Region"
        DEPARTMENT = "DEPARTMENT", "Department"
        DISTRICT = "DISTRICT", "District"
        COUNTY = "COUNTY", "County"
        OTHER = "OTHER", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    country = models.ForeignKey(Country, on_delete=models.CASCADE, related_name="divisions")
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="children"
    )
    level = models.CharField(max_length=16, choices=Level.choices)
    code = models.CharField(max_length=16, help_text="Stable code within the country (TX, 69, LT).")
    name = models.CharField(max_length=128)
    translations = models.JSONField(default=dict, blank=True)
    legal_jurisdiction = models.ForeignKey(
        Jurisdiction, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["country", "level", "name"]
        constraints = [
            models.UniqueConstraint(fields=["country", "code"], name="unique_division_code")
        ]
        indexes = [models.Index(fields=["country", "level", "parent"])]

    def __str__(self) -> str:
        return f"{self.name} ({self.country_id}-{self.code})"


class City(models.Model):
    """Stable city identity: same-named cities in different divisions/countries are distinct."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    country = models.ForeignKey(Country, on_delete=models.CASCADE, related_name="cities")
    division = models.ForeignKey(
        AdministrativeDivision,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cities",
        help_text="Most specific division the city belongs to.",
    )
    name = models.CharField(max_length=128)
    ascii_name = models.CharField(max_length=128, help_text="Accent-folded, lowercase; for search.")
    translations = models.JSONField(default=dict, blank=True)
    population = models.PositiveIntegerField(null=True, blank=True)
    latitude = models.DecimalField(max_digits=8, decimal_places=5, null=True, blank=True)
    longitude = models.DecimalField(max_digits=8, decimal_places=5, null=True, blank=True)
    geonames_id = models.PositiveIntegerField(null=True, blank=True, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-population", "name"]
        verbose_name_plural = "cities"
        indexes = [
            models.Index(fields=["country", "ascii_name"]),
            models.Index(fields=["division"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.country_id})"
