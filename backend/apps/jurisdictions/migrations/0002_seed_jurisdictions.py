import uuid

from django.db import migrations

JURISDICTIONS = [
    ("US", "United States", None),
    ("US-FED", "U.S. Federal", "US"),
    ("US-NY", "New York", "US"),
    ("US-CA", "California", "US"),
    ("US-TX", "Texas", "US"),
    ("US-GA", "Georgia", "US"),
]


def seed_jurisdictions(apps, schema_editor):
    Jurisdiction = apps.get_model("jurisdictions", "Jurisdiction")
    codes_to_ids = {}
    for sort_order, (code, display_name, parent_code) in enumerate(JURISDICTIONS):
        jurisdiction, _ = Jurisdiction.objects.get_or_create(
            code=code,
            defaults={
                "id": uuid.uuid4(),
                "display_name": display_name,
                "sort_order": sort_order,
                "parent_id": codes_to_ids.get(parent_code),
            },
        )
        codes_to_ids[code] = jurisdiction.id


def remove_jurisdictions(apps, schema_editor):
    Jurisdiction = apps.get_model("jurisdictions", "Jurisdiction")
    Jurisdiction.objects.filter(code__in=[code for code, _, _ in JURISDICTIONS]).delete()


class Migration(migrations.Migration):
    dependencies = [("jurisdictions", "0001_initial")]

    operations = [migrations.RunPython(seed_jurisdictions, remove_jurisdictions)]
