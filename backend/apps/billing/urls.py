from django.urls import path

from .views import (
    InvoiceDetailView,
    InvoiceIssueView,
    InvoiceListCreateView,
    InvoicePaymentView,
    InvoiceVoidView,
    OrganizationSubscriptionView,
    PortalInvoiceListView,
    PortalInvoicePayView,
    SubscriptionCancelView,
    SubscriptionPlanListView,
)

urlpatterns = [
    path("plans/", SubscriptionPlanListView.as_view(), name="billing-plan-list"),
    path("subscription/", OrganizationSubscriptionView.as_view(), name="billing-subscription"),
    path(
        "subscription/cancel/",
        SubscriptionCancelView.as_view(),
        name="billing-subscription-cancel",
    ),
    path("invoices/", InvoiceListCreateView.as_view(), name="invoice-list"),
    path("invoices/<uuid:invoice_id>/", InvoiceDetailView.as_view(), name="invoice-detail"),
    path("invoices/<uuid:invoice_id>/issue/", InvoiceIssueView.as_view(), name="invoice-issue"),
    path("invoices/<uuid:invoice_id>/void/", InvoiceVoidView.as_view(), name="invoice-void"),
    path(
        "invoices/<uuid:invoice_id>/payments/",
        InvoicePaymentView.as_view(),
        name="invoice-payment",
    ),
    path(
        "portal/clients/<uuid:client_id>/invoices/",
        PortalInvoiceListView.as_view(),
        name="portal-invoice-list",
    ),
    path(
        "portal/clients/<uuid:client_id>/invoices/<uuid:invoice_id>/pay/",
        PortalInvoicePayView.as_view(),
        name="portal-invoice-pay",
    ),
]
