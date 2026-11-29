"""Localized names for professional types/practice areas, plus country-specific professions.

Translations are reference-data translations (fr, es) matching the languages the web app
ships. Country-specific types encode real structural differences between legal professions:
civil-law notaries and judicial officers, the split solicitor/barrister profession, and the
"advocate" title used across East Africa and South Asia.
"""

from django.db import migrations

TYPE_TRANSLATIONS = {
    "CRIMINAL_DEFENSE_ATTORNEY": ("Avocat pénaliste", "Abogado penalista"),
    "PERSONAL_INJURY_ATTORNEY": ("Avocat en dommage corporel", "Abogado de lesiones personales"),
    "IMMIGRATION_ATTORNEY": ("Avocat en droit de l'immigration", "Abogado de inmigración"),
    "FAMILY_LAW_ATTORNEY": ("Avocat en droit de la famille", "Abogado de familia"),
    "CORPORATE_ATTORNEY": ("Avocat d'affaires", "Abogado corporativo"),
    "EMPLOYMENT_ATTORNEY": ("Avocat en droit du travail", "Abogado laboralista"),
    "CIVIL_LITIGATION_ATTORNEY": ("Avocat en contentieux civil", "Abogado litigante civil"),
    "REAL_ESTATE_ATTORNEY": ("Avocat en droit immobilier", "Abogado inmobiliario"),
    "BANKRUPTCY_ATTORNEY": (
        "Avocat en procédures collectives",
        "Abogado concursal",
    ),
    "ESTATE_PLANNING_ATTORNEY": (
        "Avocat en successions et patrimoine",
        "Abogado de sucesiones y patrimonio",
    ),
    "TAX_ATTORNEY": ("Avocat fiscaliste", "Abogado tributarista"),
    "IP_ATTORNEY": (
        "Avocat en propriété intellectuelle",
        "Abogado de propiedad intelectual",
    ),
    "HEALTHCARE_ATTORNEY": ("Avocat en droit de la santé", "Abogado de derecho sanitario"),
    "GOVERNMENT_ATTORNEY": ("Juriste du secteur public", "Abogado del sector público"),
    "PUBLIC_DEFENDER": ("Avocat commis d'office", "Defensor público"),
    "PROSECUTOR": ("Procureur / Ministère public", "Fiscal / Ministerio público"),
    "GENERAL_PRACTICE_ATTORNEY": ("Avocat généraliste", "Abogado generalista"),
    "PARALEGAL": ("Assistant juridique", "Asistente jurídico (paralegal)"),
    "LEGAL_ASSISTANT": ("Secrétaire juridique", "Secretario jurídico"),
    "FIRM_ADMINISTRATOR": ("Administrateur de cabinet", "Administrador del despacho"),
    "COMPLIANCE_OFFICER": ("Responsable conformité", "Responsable de cumplimiento"),
    "BILLING_ADMINISTRATOR": ("Responsable facturation", "Responsable de facturación"),
    "INVESTIGATOR": ("Enquêteur", "Investigador"),
    "EXPERT_WITNESS": ("Expert judiciaire", "Perito"),
    "MEDIATOR": ("Médiateur", "Mediador"),
    "TRANSLATOR": ("Traducteur / Interprète", "Traductor / Intérprete"),
    "OTHER_LEGAL_PROFESSIONAL": ("Autre professionnel du droit", "Otro profesional jurídico"),
}

SPLIT_PROFESSION_COUNTRIES = ["GB", "IE", "AU", "NZ", "HK"]
ADVOCATE_COUNTRIES = ["KE", "UG", "TZ", "RW", "IN", "PK", "ZA", "MU", "CM", "ET", "AE", "IL"]

# (code, display_name, category, fr, es, legal_systems, countries)
NEW_TYPES = [
    ("NOTARY", "Notary (civil-law notary)", "ATTORNEY", "Notaire", "Notario",
     ["CIVIL_LAW", "MIXED"], []),
    ("JUDICIAL_OFFICER", "Judicial Officer / Bailiff", "ATTORNEY",
     "Commissaire de justice (huissier)", "Oficial de justicia", ["CIVIL_LAW", "MIXED"], []),
    ("SOLICITOR", "Solicitor", "ATTORNEY", "Solicitor", "Solicitor", [],
     SPLIT_PROFESSION_COUNTRIES),
    ("BARRISTER", "Barrister", "ATTORNEY", "Barrister", "Barrister", [],
     SPLIT_PROFESSION_COUNTRIES),
    ("ADVOCATE", "Advocate", "ATTORNEY", "Avocat (Advocate)", "Abogado (Advocate)", [],
     ADVOCATE_COUNTRIES),
    ("IN_HOUSE_COUNSEL", "In-house Legal Counsel", "ATTORNEY", "Juriste d'entreprise",
     "Asesor jurídico interno", [], []),
]

AREA_TRANSLATIONS = {
    "CRIMINAL_DEFENSE": ("Droit pénal", "Derecho penal"),
    "PERSONAL_INJURY": ("Dommage corporel", "Lesiones personales"),
    "IMMIGRATION": ("Droit des étrangers et immigration", "Inmigración"),
    "FAMILY_LAW": ("Droit de la famille", "Derecho de familia"),
    "CORPORATE": ("Droit des sociétés", "Derecho societario"),
    "EMPLOYMENT": ("Droit du travail", "Derecho laboral"),
    "CIVIL_LITIGATION": ("Contentieux civil", "Litigio civil"),
    "REAL_ESTATE": ("Droit immobilier et foncier", "Derecho inmobiliario"),
    "BANKRUPTCY": ("Procédures collectives", "Derecho concursal"),
    "ESTATE_PLANNING": ("Successions et patrimoine", "Sucesiones y patrimonio"),
    "TAX": ("Droit fiscal", "Derecho tributario"),
    "INTELLECTUAL_PROPERTY": ("Propriété intellectuelle", "Propiedad intelectual"),
    "HEALTHCARE": ("Droit de la santé", "Derecho sanitario"),
    "GENERAL_PRACTICE": ("Pratique générale", "Práctica general"),
}

NEW_AREAS = [
    ("COMMERCIAL", "Commercial & Business Law", "Droit commercial et des affaires",
     "Derecho mercantil"),
    ("ARBITRATION", "Arbitration & ADR", "Arbitrage et modes alternatifs",
     "Arbitraje y métodos alternativos"),
    ("ADMINISTRATIVE", "Administrative & Public Law", "Droit administratif et public",
     "Derecho administrativo y público"),
    ("BANKING_FINANCE", "Banking & Finance", "Droit bancaire et financier",
     "Derecho bancario y financiero"),
    ("HUMAN_RIGHTS", "Human Rights", "Droits de l'homme", "Derechos humanos"),
]


def forwards(apps, schema_editor):
    ProfessionalType = apps.get_model("professionals", "ProfessionalType")
    PracticeArea = apps.get_model("professionals", "PracticeArea")
    LegalSystem = apps.get_model("jurisdictions", "LegalSystem")

    for code, (fr, es) in TYPE_TRANSLATIONS.items():
        ProfessionalType.objects.filter(code=code).update(translations={"fr": fr, "es": es})

    next_sort = (ProfessionalType.objects.order_by("-sort_order").first().sort_order or 0) + 1
    for offset, (code, name, category, fr, es, systems, countries) in enumerate(NEW_TYPES):
        professional_type, _ = ProfessionalType.objects.update_or_create(
            code=code,
            defaults={
                "display_name": name,
                "category": category,
                "translations": {"fr": fr, "es": es},
                "sort_order": next_sort + offset,
            },
        )
        professional_type.legal_systems.set(LegalSystem.objects.filter(code__in=systems))
        professional_type.countries.set(countries)

    for code, (fr, es) in AREA_TRANSLATIONS.items():
        PracticeArea.objects.filter(code=code).update(translations={"fr": fr, "es": es})
    next_sort = (PracticeArea.objects.order_by("-sort_order").first().sort_order or 0) + 1
    for offset, (code, name, fr, es) in enumerate(NEW_AREAS):
        PracticeArea.objects.update_or_create(
            code=code,
            defaults={
                "display_name": name,
                "translations": {"fr": fr, "es": es},
                "sort_order": next_sort + offset,
            },
        )


def backwards(apps, schema_editor):
    apps.get_model("professionals", "ProfessionalType").objects.filter(
        code__in=[row[0] for row in NEW_TYPES], legal_professionals__isnull=True
    ).delete()
    apps.get_model("professionals", "PracticeArea").objects.filter(
        code__in=[row[0] for row in NEW_AREAS]
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("professionals", "0006_country_and_language"),
        ("jurisdictions", "0005_seed_world_reference_data"),
    ]

    operations = [migrations.RunPython(forwards, backwards)]
