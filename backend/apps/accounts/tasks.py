"""Celery tasks for asynchronous, retried email delivery.

Kept separate from `delivery.py` (which stays a plain synchronous function used directly by
tests and any caller that wants a synchronous send) so callers choose either the direct
synchronous seam or the async/retried one explicitly.
"""

from celery import shared_task

from .delivery import EmailDelivery, deliver_email


@shared_task(bind=True, max_retries=5, default_retry_delay=30, ignore_result=True)
def send_email_task(self, *, recipient: str, subject: str, body: str) -> None:
    try:
        deliver_email(EmailDelivery(recipient=recipient, subject=subject, body=body))
    except Exception as exc:
        raise self.retry(exc=exc) from exc
