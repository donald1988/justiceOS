"""Load cities (and optionally divisions) for one country from local GeoNames dump files.

Download once from https://download.geonames.org/export/dump/ (CC BY 4.0, attribution
required — "Geographic data © GeoNames"):
    cities15000.zip / cities5000.zip, admin1CodesASCII.txt, admin2Codes.txt

    python manage.py import_geonames --country FR --cities cities15000.txt \\
        --admin1 admin1CodesASCII.txt --admin2 admin2Codes.txt [--min-population 15000] [--dry-run]

Matching is conservative: a city is attached to an existing division by code, then by
accent-insensitive name; divisions are only created with --create-divisions. Re-running is
safe (rows are keyed by geonames_id; seeded cities with the same name are adopted, not
duplicated).
"""

import csv
import sys
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.jurisdictions.geography import fold
from apps.jurisdictions.models import AdministrativeDivision, City, Country

# GeoNames admin1 codes are numeric for some countries; map to the codes we use.
ADMIN1_ALIASES = {
    "CA": {
        "01": "AB", "02": "BC", "03": "MB", "04": "NB", "05": "NL", "07": "NS",
        "08": "ON", "09": "PE", "10": "QC", "11": "SK", "12": "YT", "13": "NT", "14": "NU",
    },
}  # fmt: skip

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))


def _read_codes(path: str | None, country: str) -> dict[str, str]:
    """{"FR.84": "Auvergne-Rhone-Alpes", ...} restricted to one country."""
    if not path:
        return {}
    codes = {}
    with Path(path).open(encoding="utf-8") as handle:
        for row in csv.reader(handle, delimiter="\t"):
            if len(row) >= 2 and row[0].startswith(f"{country}."):
                codes[row[0]] = row[1]
    return codes


class Command(BaseCommand):
    help = "Import GeoNames cities (and optionally divisions) for one country."

    def add_arguments(self, parser):
        parser.add_argument("--country", required=True)
        parser.add_argument("--cities", required=True, help="citiesNNNN.txt (tab-separated)")
        parser.add_argument("--admin1", help="admin1CodesASCII.txt")
        parser.add_argument("--admin2", help="admin2Codes.txt")
        parser.add_argument("--min-population", type=int, default=0)
        parser.add_argument("--create-divisions", action="store_true")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        code = options["country"].upper()
        country = Country.objects.filter(code=code).first()
        if country is None:
            raise CommandError(f"Unknown country {code}.")
        admin1 = _read_codes(options["admin1"], code)
        admin2 = _read_codes(options["admin2"], code)
        divisions = list(AdministrativeDivision.objects.filter(country=country))
        by_code = {d.code.upper(): d for d in divisions}
        by_name = {fold(d.name): d for d in divisions}
        aliases = ADMIN1_ALIASES.get(code, {})
        top_level = (country.division_levels or ["REGION"])[0]
        stats = {"created": 0, "updated": 0, "adopted": 0, "skipped": 0, "divisions": 0}

        def resolve(level_codes: dict[str, str], key: str, *, parent=None, level="OTHER"):
            raw = key.split(".")[-1]
            division = by_code.get(aliases.get(raw, raw).upper())
            name = level_codes.get(key, "")
            if division is None and name:
                division = by_name.get(fold(name))
            if division is None and name and options["create_divisions"]:
                division = AdministrativeDivision.objects.create(
                    country=country, parent=parent, level=level, code=raw[:16], name=name
                )
                by_code[division.code.upper()] = division
                by_name[fold(name)] = division
                stats["divisions"] += 1
            return division

        with transaction.atomic():
            with Path(options["cities"]).open(encoding="utf-8") as handle:
                for row in csv.reader(handle, delimiter="\t"):
                    if len(row) < 15 or row[8] != code or row[6] != "P":
                        continue
                    population = int(row[14] or 0)
                    if population < options["min_population"]:
                        stats["skipped"] += 1
                        continue
                    geonames_id, name = int(row[0]), row[1]
                    a1_key, a2_key = f"{code}.{row[10]}", f"{code}.{row[10]}.{row[11]}"
                    region = resolve(admin1, a1_key, level=top_level) if row[10] else None
                    division = (
                        resolve(admin2, a2_key, parent=region, level="DEPARTMENT")
                        if row[11]
                        else None
                    ) or region
                    defaults = {
                        "country": country,
                        "division": division,
                        "name": name,
                        "ascii_name": fold(name),
                        "population": population or None,
                        "latitude": round(float(row[4]), 5),
                        "longitude": round(float(row[5]), 5),
                    }
                    existing = City.objects.filter(geonames_id=geonames_id).first()
                    if existing is None:
                        seeded = City.objects.filter(
                            country=country,
                            geonames_id__isnull=True,
                            ascii_name=fold(name),
                            division=division,
                        ).first()
                        if seeded is not None:
                            for field, value in defaults.items():
                                setattr(seeded, field, value)
                            seeded.geonames_id = geonames_id
                            seeded.save()
                            stats["adopted"] += 1
                        else:
                            City.objects.create(geonames_id=geonames_id, **defaults)
                            stats["created"] += 1
                    else:
                        for field, value in defaults.items():
                            setattr(existing, field, value)
                        existing.save()
                        stats["updated"] += 1
            if options["dry_run"]:
                transaction.set_rollback(True)

        prefix = "[dry run] " if options["dry_run"] else ""
        self.stdout.write(self.style.SUCCESS(f"{prefix}{code}: {stats}"))
