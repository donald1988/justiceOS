"""JusticeOS starter engagement-letter templates (en/fr/es), visible to every firm to copy."""

from django.db import migrations

from apps.contracts.starter_templates import ENGAGEMENT


def seed(apps, schema_editor):
    ContractTemplate = apps.get_model("contracts", "ContractTemplate")
    for language, template in ENGAGEMENT.items():
        ContractTemplate.objects.update_or_create(
            organization=None,
            name=template["name"],
            defaults={
                "description": template["description"],
                "language": language,
                "variables": template["variables"],
                "sections": [
                    {"id": section_id, "heading": heading, "body": body}
                    for section_id, heading, body in template["sections"]
                ],
            },
        )


def unseed(apps, schema_editor):
    ContractTemplate = apps.get_model("contracts", "ContractTemplate")
    names = [template["name"] for template in ENGAGEMENT.values()]
    ContractTemplate.objects.filter(organization=None, name__in=names).delete()


class Migration(migrations.Migration):
    dependencies = [("contracts", "0001_initial")]

    operations = [migrations.RunPython(seed, unseed)]
