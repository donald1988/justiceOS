from django.core.management.base import BaseCommand

from apps.billing.subscriptions import run_subscription_billing


class Command(BaseCommand):
    help = "Open renewal charges for paid plans and mark firms past due (runs daily via Celery)."

    def handle(self, *args, **options):
        result = run_subscription_billing()
        self.stdout.write(self.style.SUCCESS(f"Subscription billing done: {result}"))
