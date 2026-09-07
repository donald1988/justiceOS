import uuid

from django.db import migrations


PROFESSIONAL_TYPES = [
    ("CRIMINAL_DEFENSE_ATTORNEY", "Criminal Defense Attorney", "ATTORNEY"),
    ("PERSONAL_INJURY_ATTORNEY", "Personal Injury Attorney", "ATTORNEY"),
    ("IMMIGRATION_ATTORNEY", "Immigration Attorney", "ATTORNEY"),
    ("FAMILY_LAW_ATTORNEY", "Family Law Attorney", "ATTORNEY"),
    ("CORPORATE_ATTORNEY", "Corporate Attorney", "ATTORNEY"),
    ("EMPLOYMENT_ATTORNEY", "Employment Attorney", "ATTORNEY"),
    ("CIVIL_LITIGATION_ATTORNEY", "Civil Litigation Attorney", "ATTORNEY"),
    ("REAL_ESTATE_ATTORNEY", "Real Estate Attorney", "ATTORNEY"),
    ("BANKRUPTCY_ATTORNEY", "Bankruptcy Attorney", "ATTORNEY"),
    ("ESTATE_PLANNING_ATTORNEY", "Estate Planning Attorney", "ATTORNEY"),
    ("TAX_ATTORNEY", "Tax Attorney", "ATTORNEY"),
    ("IP_ATTORNEY", "Intellectual Property Attorney", "ATTORNEY"),
    ("HEALTHCARE_ATTORNEY", "Healthcare Attorney", "ATTORNEY"),
    ("GOVERNMENT_ATTORNEY", "Government Attorney", "ATTORNEY"),
    ("PUBLIC_DEFENDER", "Public Defender", "ATTORNEY"),
    ("PROSECUTOR", "Prosecutor", "ATTORNEY"),
    ("GENERAL_PRACTICE_ATTORNEY", "General Practice Attorney", "ATTORNEY"),
    ("PARALEGAL", "Paralegal", "SUPPORT"),
    ("LEGAL_ASSISTANT", "Legal Assistant", "SUPPORT"),
    ("FIRM_ADMINISTRATOR", "Firm Administrator", "SUPPORT"),
    ("COMPLIANCE_OFFICER", "Compliance Officer", "SUPPORT"),
    ("BILLING_ADMINISTRATOR", "Billing Administrator", "SUPPORT"),
    ("INVESTIGATOR", "Investigator", "SUPPORT"),
    ("EXPERT_WITNESS", "Expert Witness", "SUPPORT"),
    ("MEDIATOR", "Mediator", "SUPPORT"),
    ("TRANSLATOR", "Translator", "SUPPORT"),
    ("OTHER_LEGAL_PROFESSIONAL", "Other Legal Professional", "OTHER"),
]

PRACTICE_AREAS = [
    ("CRIMINAL_DEFENSE", "Criminal Defense"),
    ("PERSONAL_INJURY", "Personal Injury"),
    ("IMMIGRATION", "Immigration"),
    ("FAMILY_LAW", "Family Law"),
    ("CORPORATE", "Corporate"),
    ("EMPLOYMENT", "Employment"),
    ("CIVIL_LITIGATION", "Civil Litigation"),
    ("REAL_ESTATE", "Real Estate"),
    ("BANKRUPTCY", "Bankruptcy"),
    ("ESTATE_PLANNING", "Estate Planning"),
    ("TAX", "Tax"),
    ("INTELLECTUAL_PROPERTY", "Intellectual Property"),
    ("HEALTHCARE", "Healthcare"),
    ("GENERAL_PRACTICE", "General Practice"),
]


def seed_reference_data(apps, schema_editor):
    ProfessionalType = apps.get_model("professionals", "ProfessionalType")
    PracticeArea = apps.get_model("professionals", "PracticeArea")
    for sort_order, (code, display_name, category) in enumerate(PROFESSIONAL_TYPES):
        ProfessionalType.objects.get_or_create(
            code=code,
            defaults={
                "id": uuid.uuid4(),
                "display_name": display_name,
                "category": category,
                "sort_order": sort_order,
            },
        )
    for sort_order, (code, display_name) in enumerate(PRACTICE_AREAS):
        PracticeArea.objects.get_or_create(
            code=code,
            defaults={"id": uuid.uuid4(), "display_name": display_name, "sort_order": sort_order},
        )


def remove_reference_data(apps, schema_editor):
    ProfessionalType = apps.get_model("professionals", "ProfessionalType")
    PracticeArea = apps.get_model("professionals", "PracticeArea")
    ProfessionalType.objects.filter(code__in=[code for code, _, _ in PROFESSIONAL_TYPES]).delete()
    PracticeArea.objects.filter(code__in=[code for code, _ in PRACTICE_AREAS]).delete()


class Migration(migrations.Migration):
    dependencies = [("professionals", "0001_initial")]

    operations = [migrations.RunPython(seed_reference_data, remove_reference_data)]
