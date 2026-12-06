"""Country/language resolution used by accounts, organizations, professionals and clients.

The one place that knows how to turn user input ("CM", "fr") into reference rows and how to
derive sensible defaults. Callers never hardcode country behavior.
"""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from .models import Country, CountryWaitlistEntry, Jurisdiction, Language

FALLBACK_LANGUAGE = "en"
FALLBACK_COUNTRY = "US"


def get_country(code: str | None, *, required: bool = False) -> Country | None:
    if not code:
        if required:
            raise ValidationError("Country is required.")
        return None
    country = (
        Country.objects.select_related("default_language", "legal_system")
        .filter(code=code.strip().upper(), is_active=True)
        .first()
    )
    if country is None:
        raise ValidationError(f"Unknown or unsupported country: {code}.")
    return country


def get_language(code: str | None) -> Language | None:
    if not code:
        return None
    language = Language.objects.filter(code=code.strip().lower(), is_active=True).first()
    if language is None:
        raise ValidationError(f"Unknown or unsupported language: {code}.")
    return language


def get_languages(codes: list[str] | None) -> list[Language]:
    if not codes:
        return []
    normalized = list(dict.fromkeys(code.strip().lower() for code in codes if code))
    languages = list(Language.objects.filter(code__in=normalized, is_active=True))
    missing = set(normalized) - {language.code for language in languages}
    if missing:
        raise ValidationError(f"Unknown or unsupported language(s): {', '.join(sorted(missing))}.")
    order = {code: index for index, code in enumerate(normalized)}
    return sorted(languages, key=lambda language: order[language.code])


def default_ui_language(country: Country | None) -> Language:
    """The best interface language for a country: its default if the app ships it, else the
    first official language the app ships, else English."""
    if country is not None:
        if country.default_language.is_ui_available:
            return country.default_language
        shipped = country.official_languages.filter(is_ui_available=True).order_by("sort_order")
        if first := shipped.first():
            return first
    return Language.objects.get(code=FALLBACK_LANGUAGE)


def build_locale(language: Language | None, country: Country | None) -> str:
    """BCP 47 tag, e.g. fr + CM -> "fr-CM"."""
    language_code = language.code if language else FALLBACK_LANGUAGE
    return f"{language_code}-{country.code}" if country else language_code


def ensure_workspaces_allowed(country: Country) -> None:
    if not country.allows_workspaces:
        raise CountryNotAvailableError(country)


class CountryNotAvailableError(ValidationError):
    def __init__(self, country: Country) -> None:
        self.country = country
        super().__init__(
            f"JusticeOS is not available in {country.english_name} yet. "
            "Join the waitlist and we'll notify you when it opens.",
            code="country_not_available",
        )


def join_waitlist(
    *,
    country: Country,
    email: str,
    user=None,
    organization_name: str = "",
    organization_type: str = "",
    language: Language | None = None,
) -> tuple[CountryWaitlistEntry, bool]:
    """Idempotent per (country, email). Returns (entry, created)."""
    email = email.strip().lower()
    existing = CountryWaitlistEntry.objects.filter(country=country, email=email).first()
    if existing is not None:
        return existing, False
    try:
        with transaction.atomic():
            entry = CountryWaitlistEntry.objects.create(
                country=country,
                email=email,
                user=user,
                organization_name=organization_name[:255],
                organization_type=organization_type[:32],
                language=language,
            )
    except IntegrityError:  # concurrent duplicate
        return CountryWaitlistEntry.objects.get(country=country, email=email), False
    return entry, True


def request_language_code(request) -> str:
    """Language for localizing reference-data names: ?lang=, then Accept-Language, then en."""
    candidate = request.query_params.get("lang") if hasattr(request, "query_params") else None
    if not candidate:
        header = request.META.get("HTTP_ACCEPT_LANGUAGE", "")
        candidate = header.split(",")[0].split(";")[0].strip() if header else ""
    return (candidate.split("-")[0].lower() or FALLBACK_LANGUAGE)[:8]


def localized_name(obj, language_code: str, *, field: str = "display_name") -> str:
    translations = getattr(obj, "translations", None) or {}
    return translations.get(language_code) or getattr(obj, field)


def applicable_jurisdictions(jurisdiction: Jurisdiction) -> list[Jurisdiction]:
    """The jurisdiction whose law governs a matter, plus every layer of law above it.

    Texas -> [Texas, United States]; Cameroon -> [Cameroon, OHADA, CEMAC]; France -> [France, EU].
    Supranational bodies come from the country's `supranational_bodies`. This is about governing
    law only; a client's or lawyer's location never feeds into it.
    """
    chain: list[Jurisdiction] = []
    seen: set = set()
    current: Jurisdiction | None = jurisdiction
    country_code = None
    while current is not None and current.id not in seen:
        seen.add(current.id)
        chain.append(current)
        country_code = country_code or current.country_id
        current = current.parent
    if country_code:
        country = Country.objects.filter(code=country_code).first()
        bodies = list(country.supranational_bodies or []) if country else []
        if bodies:
            chain.extend(
                Jurisdiction.objects.filter(
                    code__in=bodies, level=Jurisdiction.Level.SUPRANATIONAL, is_active=True
                ).exclude(id__in=seen)
            )
    return chain
