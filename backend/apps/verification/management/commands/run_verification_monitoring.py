from django.core.management.base import BaseCommand

from apps.verification.monitoring import run_monitoring


class Command(BaseCommand):
    help = (
        "Re-check every lawyer now: expired licences and IDs, due register re-checks, "
        "evidence past its retention period. Celery beat runs this daily."
    )

    def handle(self, *args, **options):
        result = run_monitoring()
        for key, value in result.items():
            self.stdout.write(f"{key.replace('_', ' ')}: {value}")
