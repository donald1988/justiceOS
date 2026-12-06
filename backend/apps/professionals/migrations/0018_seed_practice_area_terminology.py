# ruff: noqa: E501
"""Country terminology for the global practice-area taxonomy (US, CM, FR, CA).

Names only — no area is hidden by default; availability is configured per country in the
admin. Names follow common usage in each jurisdiction and are not a legal classification.
Fills only countries/areas without an existing row, so admin edits are never overwritten.
"""

from django.db import migrations

TERMS = {
    "US": {
        "CORPORATE": {"en": "Business Law"},
        "REAL_ESTATE": {"en": "Real Estate Law"},
        "FAMILY_LAW": {"en": "Family Law"},
        "IMMIGRATION": {"en": "Immigration Law"},
        "CRIMINAL_DEFENSE": {"en": "Criminal Defense"},
        "PERSONAL_INJURY": {"en": "Personal Injury"},
        "ESTATE_PLANNING": {"en": "Wills, Trusts & Estates"},
        "EMPLOYMENT": {"en": "Employment & Labor Law"},
        "TAX": {"en": "Tax Law"},
    },
    "CM": {
        "FAMILY_LAW": {"fr": "Droit de la famille", "en": "Family law"},
        "COMMERCIAL": {"fr": "Droit des affaires", "en": "Business law"},
        "CORPORATE": {"fr": "Droit des sociétés (OHADA)", "en": "Company law (OHADA)"},
        "REAL_ESTATE": {"fr": "Droit foncier et immobilier", "en": "Land and property law"},
        "EMPLOYMENT": {"fr": "Droit du travail", "en": "Labour law"},
        "CRIMINAL_DEFENSE": {"fr": "Droit pénal", "en": "Criminal law"},
        "ESTATE_PLANNING": {"fr": "Droit des successions", "en": "Succession law"},
        "BANKRUPTCY": {"fr": "Procédures collectives (OHADA)", "en": "Insolvency proceedings (OHADA)"},
        "PERSONAL_INJURY": {"fr": "Responsabilité civile et indemnisation", "en": "Personal injury and compensation"},
        "ARBITRATION": {"fr": "Arbitrage et médiation (OHADA)", "en": "Arbitration and mediation (OHADA)"},
    },
    "FR": {
        "FAMILY_LAW": {"fr": "Droit de la famille"},
        "REAL_ESTATE": {"fr": "Droit immobilier"},
        "EMPLOYMENT": {"fr": "Droit du travail"},
        "CRIMINAL_DEFENSE": {"fr": "Droit pénal"},
        "COMMERCIAL": {"fr": "Droit commercial"},
        "CORPORATE": {"fr": "Droit des sociétés"},
        "BANKRUPTCY": {"fr": "Entreprises en difficulté"},
        "ESTATE_PLANNING": {"fr": "Droit des successions et du patrimoine"},
        "PERSONAL_INJURY": {"fr": "Réparation du préjudice corporel"},
        "IMMIGRATION": {"fr": "Droit des étrangers"},
        "ADMINISTRATIVE": {"fr": "Droit public et administratif"},
        "TAX": {"fr": "Droit fiscal"},
    },
    "CA": {
        "ESTATE_PLANNING": {"en": "Wills and estates", "fr": "Successions et testaments"},
        "EMPLOYMENT": {"en": "Employment and labour law", "fr": "Droit du travail"},
        "REAL_ESTATE": {"en": "Real estate law", "fr": "Droit immobilier"},
        "FAMILY_LAW": {"en": "Family law", "fr": "Droit de la famille"},
        "CRIMINAL_DEFENSE": {"en": "Criminal law", "fr": "Droit criminel"},
        "BANKRUPTCY": {"en": "Bankruptcy and insolvency", "fr": "Faillite et insolvabilité"},
    },
}


def seed(apps, schema_editor):
    PracticeArea = apps.get_model("professionals", "PracticeArea")
    PracticeAreaCountry = apps.get_model("professionals", "PracticeAreaCountry")
    Country = apps.get_model("jurisdictions", "Country")
    areas = {area.code: area for area in PracticeArea.objects.all()}
    for country_code, names in TERMS.items():
        country = Country.objects.filter(code=country_code).first()
        if country is None:
            continue
        for area_code, local_names in names.items():
            if area_code in areas:
                PracticeAreaCountry.objects.get_or_create(
                    practice_area=areas[area_code], country=country, defaults={"local_names": local_names}
                )


class Migration(migrations.Migration):
    dependencies = [
        ("professionals", "0017_practice_area_country"),
        ("jurisdictions", "0007_seed_geography"),
    ]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
