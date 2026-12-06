from django.urls import path

from .views import (
    PortalClientDisconnectView,
    PortalClientListView,
    PortalConnectCodeView,
    PortalDocumentDetailView,
    PortalDocumentDownloadView,
    PortalMatterDetailView,
    PortalMatterDocumentListView,
    PortalMatterListView,
    PortalMatterMessageListView,
)

urlpatterns = [
    path("clients/", PortalClientListView.as_view(), name="portal-client-list"),
    path("connect-code/", PortalConnectCodeView.as_view(), name="portal-connect-code"),
    path(
        "clients/<uuid:client_id>/disconnect/",
        PortalClientDisconnectView.as_view(),
        name="portal-client-disconnect",
    ),
    path(
        "clients/<uuid:client_id>/matters/",
        PortalMatterListView.as_view(),
        name="portal-matter-list",
    ),
    path(
        "clients/<uuid:client_id>/matters/<uuid:matter_id>/",
        PortalMatterDetailView.as_view(),
        name="portal-matter-detail",
    ),
    path(
        "clients/<uuid:client_id>/matters/<uuid:matter_id>/documents/",
        PortalMatterDocumentListView.as_view(),
        name="portal-matter-document-list",
    ),
    path(
        "clients/<uuid:client_id>/matters/<uuid:matter_id>/messages/",
        PortalMatterMessageListView.as_view(),
        name="portal-matter-message-list",
    ),
    path(
        "clients/<uuid:client_id>/documents/<uuid:document_id>/",
        PortalDocumentDetailView.as_view(),
        name="portal-document-detail",
    ),
    path(
        "clients/<uuid:client_id>/documents/<uuid:document_id>/download/",
        PortalDocumentDownloadView.as_view(),
        name="portal-document-download",
    ),
]
