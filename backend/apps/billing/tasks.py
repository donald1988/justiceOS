from celery import shared_task

from .subscriptions import run_subscription_billing


@shared_task
def run_subscription_billing_task() -> dict:
    """Daily: open renewal charges and mark firms past due (or current again)."""
    return run_subscription_billing()
