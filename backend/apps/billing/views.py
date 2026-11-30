from django.core.exceptions import ValidationError
from rest_framework import permissions, status
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.clients.models import Client
from apps.matters.models import Matter
from apps.matters.policies import has_matter_access
from apps.organizations.models import OrganizationMembership
from apps.organizations.policies import has_permission

from .invoicing import (
    LineInput,
    can_manage_invoices,
    can_view_invoices,
    create_invoice,
    invoices_visible_to,
    issue_invoice,
    pay_invoice_online,
    portal_invoices_for,
    record_manual_payment,
    update_draft,
    void_invoice,
)
from .models import SubscriptionPlan
from .serializers import (
    InvoiceCreateSerializer,
    InvoiceSerializer,
    InvoiceUpdateSerializer,
    InvoiceVoidSerializer,
    OrganizationSubscriptionSerializer,
    PaymentCreateSerializer,
    PaymentSerializer,
    PortalPaymentSerializer,
    SubscribeSerializer,
    SubscriptionPlanSerializer,
)
from .services import cancel_subscription, current_subscription, seat_usage, subscribe_organization


def _active_membership(request):
    scope = getattr(request, "tenant_scope", None)
    if scope is None:
        return None
    return (
        OrganizationMembership.objects.select_related("organization")
        .filter(id=scope.membership_id, user=request.user, is_active=True)
        .first()
    )


class SubscriptionPlanListView(APIView):
    """Public pricing catalog; no authentication required so prospects can see plans."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        plans = SubscriptionPlan.objects.filter(is_active=True)
        return Response(SubscriptionPlanSerializer(plans, many=True).data)


class OrganizationSubscriptionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        subscription = current_subscription(organization=membership.organization)
        payload = OrganizationSubscriptionSerializer(subscription).data
        payload["seats_used"] = seat_usage(organization=membership.organization)
        return Response(payload)

    def post(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        if not has_permission(membership=membership, permission_code="organization.billing_manage"):
            return Response({"detail": "Billing access denied."}, status=status.HTTP_403_FORBIDDEN)
        serializer = SubscribeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            subscription = subscribe_organization(
                organization=membership.organization,
                plan_code=serializer.validated_data["plan_code"],
                actor=request.user,
            )
        except ValidationError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(OrganizationSubscriptionSerializer(subscription).data)


class SubscriptionCancelView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        if not has_permission(membership=membership, permission_code="organization.billing_manage"):
            return Response({"detail": "Billing access denied."}, status=status.HTTP_403_FORBIDDEN)
        subscription = cancel_subscription(organization=membership.organization, actor=request.user)
        return Response(OrganizationSubscriptionSerializer(subscription).data)


# --- client invoicing ------------------------------------------------------------------------


def _line_inputs(rows) -> list[LineInput]:
    return [LineInput(**row) for row in rows]


def _invoice_or_404(membership, invoice_id):
    return invoices_visible_to(membership).filter(id=invoice_id).first()


class InvoiceListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None or not can_view_invoices(membership):
            return Response({"detail": "Billing access denied."}, status=status.HTTP_403_FORBIDDEN)
        invoices = invoices_visible_to(membership)
        if status_filter := request.query_params.get("status"):
            invoices = invoices.filter(status=status_filter.upper())
        if client_id := request.query_params.get("client"):
            invoices = invoices.filter(client_id=client_id)
        paginator = LimitOffsetPagination()
        page = paginator.paginate_queryset(invoices, request, view=self)
        return paginator.get_paginated_response(InvoiceSerializer(page, many=True).data)

    def post(self, request):
        membership = _active_membership(request)
        if membership is None or not can_manage_invoices(membership):
            return Response({"detail": "Billing access denied."}, status=status.HTTP_403_FORBIDDEN)
        serializer = InvoiceCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        organization = membership.organization
        client = Client.objects.filter(id=data["client_id"], organization=organization).first()
        if client is None:
            return Response({"detail": "Client not found."}, status=status.HTTP_404_NOT_FOUND)
        matter = None
        if data.get("matter_id"):
            matter = Matter.objects.filter(id=data["matter_id"], organization=organization).first()
            if matter is None or not has_matter_access(membership=membership, matter=matter):
                return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            invoice = create_invoice(
                organization=organization,
                client=client,
                matter=matter,
                created_by=request.user,
                currency_code=data.get("currency_code", ""),
                due_date=data.get("due_date"),
                notes=data["notes"],
                lines=_line_inputs(data["lines"]),
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            InvoiceSerializer(_invoice_or_404(membership, invoice.id)).data,
            status=status.HTTP_201_CREATED,
        )


class InvoiceDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, invoice_id):
        membership = _active_membership(request)
        if membership is None or not can_view_invoices(membership):
            return Response({"detail": "Billing access denied."}, status=status.HTTP_403_FORBIDDEN)
        invoice = _invoice_or_404(membership, invoice_id)
        if invoice is None:
            return Response({"detail": "Invoice not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(InvoiceSerializer(invoice).data)

    def patch(self, request, invoice_id):
        membership = _active_membership(request)
        if membership is None or not can_manage_invoices(membership):
            return Response({"detail": "Billing access denied."}, status=status.HTTP_403_FORBIDDEN)
        invoice = _invoice_or_404(membership, invoice_id)
        if invoice is None:
            return Response({"detail": "Invoice not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = InvoiceUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            update_draft(
                invoice=invoice,
                updated_by=request.user,
                lines=_line_inputs(data["lines"]) if "lines" in data else None,
                due_date=data.get("due_date"),
                notes=data.get("notes"),
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(InvoiceSerializer(_invoice_or_404(membership, invoice_id)).data)


class _InvoiceActionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def act(self, request, invoice):
        raise NotImplementedError

    def post(self, request, invoice_id):
        membership = _active_membership(request)
        if membership is None or not can_manage_invoices(membership):
            return Response({"detail": "Billing access denied."}, status=status.HTTP_403_FORBIDDEN)
        invoice = _invoice_or_404(membership, invoice_id)
        if invoice is None:
            return Response({"detail": "Invoice not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            self.act(request, invoice)
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(InvoiceSerializer(_invoice_or_404(membership, invoice_id)).data)


class InvoiceIssueView(_InvoiceActionView):
    def act(self, request, invoice):
        issue_invoice(invoice=invoice, issued_by=request.user)


class InvoiceVoidView(_InvoiceActionView):
    def act(self, request, invoice):
        serializer = InvoiceVoidSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        void_invoice(
            invoice=invoice, voided_by=request.user, reason=serializer.validated_data["reason"]
        )


class InvoicePaymentView(_InvoiceActionView):
    """Records a payment received outside JusticeOS (transfer, cash, mobile money, cheque)."""

    def act(self, request, invoice):
        serializer = PaymentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        record_manual_payment(
            invoice=invoice,
            recorded_by=request.user,
            amount_minor=data["amount_minor"],
            method=data["method"],
            idempotency_key=data["idempotency_key"],
            reference=data["reference"],
            received_at=data.get("received_at"),
        )


# --- client portal ---------------------------------------------------------------------------


class PortalPaymentThrottle(UserRateThrottle):
    scope = "portal_payment"
    rate = "20/hour"


class PortalInvoiceListView(APIView):
    """Issued invoices of a client account the caller has active portal access to."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, client_id):
        invoices = portal_invoices_for(user=request.user, client_id=client_id)
        return Response(InvoiceSerializer(invoices, many=True).data)


class PortalInvoicePayView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [PortalPaymentThrottle]

    def post(self, request, client_id, invoice_id):
        visible = portal_invoices_for(user=request.user, client_id=client_id)
        invoice = visible.filter(id=invoice_id).first()
        if invoice is None:
            return Response({"detail": "Invoice not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = PortalPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            payment = pay_invoice_online(
                invoice=invoice,
                payer=request.user,
                amount_minor=data["amount_minor"],
                method=data["method"],
                idempotency_key=data["idempotency_key"],
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "payment": PaymentSerializer(payment).data,
                "invoice": InvoiceSerializer(visible.get(id=invoice_id)).data,
            },
            status=status.HTTP_201_CREATED,
        )
