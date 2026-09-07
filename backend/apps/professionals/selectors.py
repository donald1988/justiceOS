from apps.organizations.models import Organization

from .models import LegalProfessional


def for_organization(organization: Organization):
    return LegalProfessional.objects.filter(organization=organization).select_related(
        "professional_type", "organization"
    )


def get_own_profile(*, organization: Organization, user) -> LegalProfessional | None:
    return (
        for_organization(organization)
        .filter(user=user)
        .prefetch_related("practice_areas__practice_area", "credentials")
        .first()
    )
