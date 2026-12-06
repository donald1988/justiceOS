from django.urls import path

from .views import (
    BrandingLogoView,
    BrandingView,
    ContractActionView,
    ContractDetailView,
    ContractListView,
    ContractPdfView,
    PortalContractActionView,
    PortalContractDetailView,
    PortalContractListView,
    PortalContractLogoView,
    PortalContractPdfView,
    TemplateCopyView,
    TemplateDetailView,
    TemplateListView,
)

urlpatterns = [
    path("", ContractListView.as_view(), name="contract-list"),
    path("templates/", TemplateListView.as_view(), name="contract-template-list"),
    path(
        "templates/<uuid:template_id>/",
        TemplateDetailView.as_view(),
        name="contract-template-detail",
    ),
    path(
        "templates/<uuid:template_id>/copy/",
        TemplateCopyView.as_view(),
        name="contract-template-copy",
    ),
    path("branding/", BrandingView.as_view(), name="contract-branding"),
    path("branding/logo/", BrandingLogoView.as_view(), name="contract-branding-logo"),
    path("<uuid:contract_id>/", ContractDetailView.as_view(), name="contract-detail"),
    path("<uuid:contract_id>/pdf/", ContractPdfView.as_view(), name="contract-pdf"),
    path(
        "<uuid:contract_id>/<str:action>/",
        ContractActionView.as_view(),
        name="contract-action",
    ),
]

portal_urlpatterns = [
    path("", PortalContractListView.as_view(), name="portal-contract-list"),
    path("<uuid:contract_id>/", PortalContractDetailView.as_view(), name="portal-contract-detail"),
    path("<uuid:contract_id>/pdf/", PortalContractPdfView.as_view(), name="portal-contract-pdf"),
    path("<uuid:contract_id>/logo/", PortalContractLogoView.as_view(), name="portal-contract-logo"),
    path(
        "<uuid:contract_id>/<str:action>/",
        PortalContractActionView.as_view(),
        name="portal-contract-action",
    ),
]
