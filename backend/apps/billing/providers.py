"""Payment provider abstraction; no real payment processor is wired yet (see ai/documents Null*
adapters for the same pattern) — this lets subscribe/cancel flows exist and be tested without
handling real card data or webhook secrets anywhere in this codebase."""

import uuid
from dataclasses import dataclass
from typing import Protocol

from .models import SubscriptionPlan


@dataclass(frozen=True)
class ProviderSubscriptionResult:
    external_subscription_id: str
    status: str


class PaymentProvider(Protocol):
    def start_subscription(
        self, *, organization_id: uuid.UUID, plan: SubscriptionPlan
    ) -> ProviderSubscriptionResult: ...

    def cancel_subscription(self, *, external_subscription_id: str) -> None: ...


class NullPaymentProvider:
    """Deterministic, no-network adapter: immediately marks any subscription active."""

    def start_subscription(
        self, *, organization_id: uuid.UUID, plan: SubscriptionPlan
    ) -> ProviderSubscriptionResult:
        return ProviderSubscriptionResult(
            external_subscription_id=f"null_{organization_id}_{plan.code}",
            status="ACTIVE",
        )

    def cancel_subscription(self, *, external_subscription_id: str) -> None:
        return None


def get_payment_provider() -> PaymentProvider:
    return NullPaymentProvider()
