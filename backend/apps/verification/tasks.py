from celery import shared_task

from .monitoring import run_monitoring


@shared_task
def run_verification_monitoring() -> dict:
    return run_monitoring()
