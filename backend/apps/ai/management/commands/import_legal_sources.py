import json
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.ai.legal_sources import upsert_legal_source
from apps.ai.models import ALLOWED_LICENCES


class Command(BaseCommand):
    help = (
        "Imports public legal sources from a JSON file: a list of records with jurisdiction, "
        "source_type, title, citation, language, publisher, url, licence, practice_areas, "
        "effective_date, retrieved_at and text. Records are matched on (url, language), so "
        "re-importing updates them; changed text is re-indexed and old chunks are kept for past "
        "citations. Only openly licensed texts are accepted. The whole file is rejected if any "
        "record is invalid."
    )

    def add_arguments(self, parser):
        parser.add_argument("path", type=Path)
        parser.add_argument(
            "--dry-run", action="store_true", help="Validate everything, then roll back."
        )

    def handle(self, *args, **options):
        try:
            records = json.loads(options["path"].read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise CommandError(f"Cannot read {options['path']}: {error}") from error
        if not isinstance(records, list):
            raise CommandError("The file must contain a JSON list of source records.")

        created = updated = 0
        with transaction.atomic():
            for position, record in enumerate(records, start=1):
                if not isinstance(record, dict):
                    raise CommandError(f"Record {position} is not an object.")
                try:
                    _source, was_created = upsert_legal_source(record)
                except ValidationError as error:
                    detail = error.message_dict if hasattr(error, "error_dict") else error.messages
                    raise CommandError(
                        f"Record {position} ({record.get('url', 'no url')}): {detail}. "
                        f"Allowed licences: {', '.join(sorted(ALLOWED_LICENCES))}."
                    ) from error
                created += was_created
                updated += not was_created
            if options["dry_run"]:
                transaction.set_rollback(True)

        prefix = "[dry run] " if options["dry_run"] else ""
        self.stdout.write(
            self.style.SUCCESS(f"{prefix}{created} source(s) created, {updated} updated.")
        )
