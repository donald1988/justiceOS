"""Creates an office per distinct city a firm's professionals are in, and links them to it.

The most common city becomes the primary office. Firms without any city-linked professional
get no office (they can add one in Settings). Existing offices are left untouched.
"""

from collections import Counter

from django.db import migrations


def backfill(apps, schema_editor):
    LegalProfessional = apps.get_model("professionals", "LegalProfessional")
    Office = apps.get_model("professionals", "Office")
    by_org: dict = {}
    for profile in LegalProfessional.objects.filter(city__isnull=False).only(
        "id", "organization_id", "city_id"
    ):
        by_org.setdefault(profile.organization_id, []).append(profile)
    for organization_id, profiles in by_org.items():
        if Office.objects.filter(organization_id=organization_id).exists():
            continue
        counts = Counter(profile.city_id for profile in profiles)
        primary_city = counts.most_common(1)[0][0]
        offices = {
            city_id: Office.objects.create(
                organization_id=organization_id, city_id=city_id, is_primary=city_id == primary_city
            )
            for city_id in counts
        }
        for profile in profiles:
            profile.offices.add(offices[profile.city_id])


class Migration(migrations.Migration):
    dependencies = [("professionals", "0015_office_legalprofessional_offices_servicearea_and_more")]

    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
