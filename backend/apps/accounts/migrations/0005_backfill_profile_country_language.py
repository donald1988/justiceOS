from django.db import migrations


def backfill(apps, schema_editor):
    """Every pre-existing account was created under the US-only release."""
    UserProfile = apps.get_model("accounts", "UserProfile")
    Language = apps.get_model("jurisdictions", "Language")
    known = set(Language.objects.values_list("code", flat=True))
    for profile in UserProfile.objects.filter(language__isnull=True):
        primary = (profile.locale or "en-US").split("-")[0].lower()
        profile.language_id = primary if primary in known else "en"
        if profile.country_id is None:
            profile.country_id = "US"
        profile.save(update_fields=["language", "country"])


class Migration(migrations.Migration):
    dependencies = [("accounts", "0004_country_and_language")]

    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
