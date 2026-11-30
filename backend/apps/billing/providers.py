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


@dataclass(frozen=True)
class ProviderPaymentResult:
    """`SUCCEEDED` when the provider settled synchronously; `PENDING` with a `redirect_url`
    when the payer must complete checkout (the provider then confirms asynchronously)."""

    external_id: str
    status: str
    redirect_url: str = ""


class PaymentProvider(Protocol):
    def start_subscription(
        self, *, organization_id: uuid.UUID, plan: SubscriptionPlan
    ) -> ProviderSubscriptionResult: ...

    def cancel_subscription(self, *, external_subscription_id: str) -> None: ...

    def collect_invoice_payment(
        self, *, invoice_id: uuid.UUID, amount_minor: int, currency_code: str, method: str
    ) -> ProviderPaymentResult: ...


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

    def collect_invoice_payment(
        self, *, invoice_id: uuid.UUID, amount_minor: int, currency_code: str, method: str
    ) -> ProviderPaymentResult:
        """Settles immediately so the client payment flow is testable end to end. A real
        adapter returns PENDING + redirect_url and confirms through a signed webhook."""
        return ProviderPaymentResult(external_id=f"null_pay_{uuid.uuid4().hex}", status="SUCCEEDED")


def get_payment_provider() -> PaymentProvider:
    return NullPaymentProvider()
