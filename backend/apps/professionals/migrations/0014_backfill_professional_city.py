"""Links existing listings to a stable City from their free-text `public_location`.

"Houston, TX" → the Houston in the TX division; "Douala" → Douala in CM. A city is linked only
when exactly one candidate matches, so an ambiguous text is left for the professional to pick.
`public_location` itself is never changed.
"""

import unicodedata

from django.db import migrations


def fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold().strip()


def backfill(apps, schema_editor):
    LegalProfessional = apps.get_model("professionals", "LegalProfessional")
    City = apps.get_model("jurisdictions", "City")
    profiles = LegalProfessional.objects.filter(city__isnull=True).exclude(public_location="")
    for profile in profiles.select_related("organization"):
        country_id = profile.organization.country_id
        if not country_id:
            continue
        name, _, region = profile.public_location.partition(",")
        candidates = City.objects.filter(country_id=country_id, ascii_name=fold(name))
        if region.strip():
            candidates = candidates.filter(division__code__iexact=region.strip())
        matches = list(candidates[:2])
        if len(matches) == 1:
            LegalProfessional.objects.filter(pk=profile.pk).update(city=matches[0])


class Migration(migrations.Migration):
    dependencies = [
        ("professionals", "0013_legalprofessional_city"),
        ("jurisdictions", "0007_seed_geography"),
    ]

    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
