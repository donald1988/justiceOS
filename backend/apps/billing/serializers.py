from django.utils import timezone
from rest_framework import serializers

from .models import (
    Invoice,
    InvoiceLineItem,
    OrganizationSubscription,
    Payment,
    SubscriptionPlan,
)
from .money import minor_exponent


class SubscriptionPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlan
        fields = [
            "code",
            "name",
            "description",
            "price_cents",
            "billing_interval",
            "seat_limit",
            "matter_limit",
            "sort_order",
        ]


class OrganizationSubscriptionSerializer(serializers.ModelSerializer):
    plan = SubscriptionPlanSerializer()

    class Meta:
        model = OrganizationSubscription
        fields = [
            "id",
            "plan",
            "status",
            "seats_purchased",
            "current_period_end",
            "canceled_at",
        ]


class SubscribeSerializer(serializers.Serializer):
    plan_code = serializers.CharField(max_length=32)


# --- client invoicing ------------------------------------------------------------------------


class InvoiceLineItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceLineItem
        fields = [
            "id",
            "position",
            "kind",
            "description",
            "quantity",
            "unit_price_minor",
            "tax_rate_bps",
            "amount_minor",
            "tax_minor",
        ]
        read_only_fields = fields


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = [
            "id",
            "amount_minor",
            "currency_code",
            "method",
            "status",
            "reference",
            "received_at",
            "created_at",
        ]
        read_only_fields = fields


class InvoiceSerializer(serializers.ModelSerializer):
    client_name = serializers.CharField(source="client.display_name", read_only=True)
    matter_title = serializers.CharField(source="matter.title", default=None, read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    balance_minor = serializers.IntegerField(read_only=True)
    currency_exponent = serializers.SerializerMethodField()
    is_overdue = serializers.SerializerMethodField()
    lines = InvoiceLineItemSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)

    class Meta:
        model = Invoice
        fields = [
            "id",
            "number",
            "status",
            "client",
            "client_name",
            "matter",
            "matter_title",
            "organization_name",
            "currency_code",
            "currency_exponent",
            "issue_date",
            "due_date",
            "is_overdue",
            "notes",
            "subtotal_minor",
            "tax_minor",
            "total_minor",
            "amount_paid_minor",
            "balance_minor",
            "lines",
            "payments",
            "created_at",
        ]
        read_only_fields = fields

    def get_currency_exponent(self, invoice) -> int:
        return minor_exponent(invoice.currency_code)

    def get_is_overdue(self, invoice) -> bool:
        return bool(
            invoice.due_date
            and invoice.balance_minor > 0
            and invoice.status in ("ISSUED", "PARTIALLY_PAID")
            and invoice.due_date < timezone.localdate()
        )


class InvoiceLineInputSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["FEE", "TIME", "EXPENSE"], default="FEE")
    description = serializers.CharField(max_length=500)
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)
    unit_price_minor = serializers.IntegerField(min_value=0, max_value=10**13)
    tax_rate_bps = serializers.IntegerField(min_value=0, max_value=10_000, default=0)


class InvoiceCreateSerializer(serializers.Serializer):
    client_id = serializers.UUIDField()
    matter_id = serializers.UUIDField(required=False, allow_null=True)
    currency_code = serializers.RegexField(r"^[A-Za-z]{3}$", required=False, allow_blank=True)
    due_date = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")
    lines = InvoiceLineInputSerializer(many=True, min_length=1, max_length=100)


class InvoiceUpdateSerializer(serializers.Serializer):
    due_date = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    lines = InvoiceLineInputSerializer(many=True, required=False, min_length=1, max_length=100)


class InvoiceVoidSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class PaymentCreateSerializer(serializers.Serializer):
    amount_minor = serializers.IntegerField(min_value=1)
    method = serializers.ChoiceField(
        choices=["CARD", "BANK_TRANSFER", "MOBILE_MONEY", "CASH", "CHECK", "OTHER"]
    )
    idempotency_key = serializers.CharField(min_length=8, max_length=64)
    reference = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    received_at = serializers.DateTimeField(required=False, allow_null=True)


class PortalPaymentSerializer(serializers.Serializer):
    amount_minor = serializers.IntegerField(min_value=1)
    method = serializers.ChoiceField(choices=["CARD", "MOBILE_MONEY", "BANK_TRANSFER"])
    idempotency_key = serializers.CharField(min_length=8, max_length=64)
