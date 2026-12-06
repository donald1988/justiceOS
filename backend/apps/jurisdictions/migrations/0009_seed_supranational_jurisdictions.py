"""Harmonised-law bodies (OHADA, EU, ...) become SUPRANATIONAL jurisdictions so legal sources can
be attached to them, and a Cameroon question can also retrieve OHADA uniform acts."""

from django.db import migrations

NAMES = {
    "OHADA": "OHADA (Organisation for the Harmonisation of Business Law in Africa)",
    "EU": "European Union",
    "CEMAC": "CEMAC (Central African Economic and Monetary Community)",
    "UEMOA": "UEMOA (West African Economic and Monetary Union)",
    "ECOWAS": "ECOWAS (Economic Community of West African States)",
    "EAC": "East African Community",
    "SADC": "Southern African Development Community",
}


def seed(apps, schema_editor):
    Country = apps.get_model("jurisdictions", "Country")
    Jurisdiction = apps.get_model("jurisdictions", "Jurisdiction")
    bodies = set(NAMES)
    for country in Country.objects.all():
        bodies.update(country.supranational_bodies or [])
    for code in sorted(bodies):
        Jurisdiction.objects.get_or_create(
            code=code[:16],
            defaults={"display_name": NAMES.get(code, code), "level": "SUPRANATIONAL"},
        )


def unseed(apps, schema_editor):
    Jurisdiction = apps.get_model("jurisdictions", "Jurisdiction")
    Jurisdiction.objects.filter(level="SUPRANATIONAL", country__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("jurisdictions", "0008_country_licensing_scope")]

    operations = [migrations.RunPython(seed, unseed)]
