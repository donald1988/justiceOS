"""Tests proving the outbox dispatcher actually publishes events (they used to be write-only)."""

import uuid

import pytest

from apps.common.models import OutboxEvent
from apps.common.tasks import MAX_RETRY_COUNT, dispatch_pending_outbox_events


@pytest.mark.django_db
def test_dispatch_publishes_a_pending_event() -> None:
    event = OutboxEvent.objects.create(
        event_type="test.event", resource_type="test", resource_id=uuid.uuid4()
    )

    dispatched = dispatch_pending_outbox_events()

    event.refresh_from_db()
    assert dispatched == 1
    assert event.status == OutboxEvent.Status.PUBLISHED
    assert event.published_at is not None


@pytest.mark.django_db
def test_dispatch_ignores_already_published_events() -> None:
    OutboxEvent.objects.create(
        event_type="test.event",
        resource_type="test",
        resource_id=uuid.uuid4(),
        status=OutboxEvent.Status.PUBLISHED,
    )

    dispatched = dispatch_pending_outbox_events()

    assert dispatched == 0


@pytest.mark.django_db
def test_dispatch_retries_and_eventually_marks_failed(monkeypatch) -> None:
    event = OutboxEvent.objects.create(
        event_type="test.event", resource_type="test", resource_id=uuid.uuid4()
    )

    class ExplodingPublisher:
        def publish(self, event: OutboxEvent) -> None:
            raise RuntimeError("boom")

    monkeypatch.setattr("apps.common.tasks.get_event_publisher", lambda: ExplodingPublisher())

    for _ in range(MAX_RETRY_COUNT):
        dispatch_pending_outbox_events()

    event.refresh_from_db()
    assert event.retry_count == MAX_RETRY_COUNT
    assert event.status == OutboxEvent.Status.FAILED
    assert event.last_error == "boom"
