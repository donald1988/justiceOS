from django.urls import path

from .views import (
    DocumentDetailView,
    DocumentDownloadView,
    DocumentListView,
    DocumentShareView,
    DocumentTemplateApplyView,
    DocumentTemplateListCreateView,
    DocumentUploadView,
)

urlpatterns = [
    path("", DocumentListView.as_view(), name="document-list"),
    path("upload/", DocumentUploadView.as_view(), name="document-upload"),
    path("<uuid:document_id>/", DocumentDetailView.as_view(), name="document-detail"),
    path("<uuid:document_id>/download/", DocumentDownloadView.as_view(), name="document-download"),
    path("<uuid:document_id>/shares/", DocumentShareView.as_view(), name="document-share"),
    path("templates/", DocumentTemplateListCreateView.as_view(), name="document-template-list"),
    path(
        "templates/<uuid:template_id>/apply/",
        DocumentTemplateApplyView.as_view(),
        name="document-template-apply",
    ),
]
