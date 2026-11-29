from django.db import migrations


def backfill(apps, schema_editor):
    """Pre-existing workspaces were all created under the US-only release."""
    Organization = apps.get_model("organizations", "Organization")
    for organization in Organization.objects.filter(country__isnull=True):
        organization.country_id = "US"
        organization.default_language_id = "en"
        organization.currency_code = "USD"
        organization.save(update_fields=["country", "default_language", "currency_code"])
        organization.working_languages.add("en")


class Migration(migrations.Migration):
    dependencies = [("organizations", "0003_country_and_language")]

    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
