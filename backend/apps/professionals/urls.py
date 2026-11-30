from django.urls import path

from .views import (
    DirectoryInquiryAcceptView,
    DirectoryInquiryConflictsView,
    DirectoryInquiryCreateView,
    DirectoryInquiryDeclineView,
    DirectoryInquiryListView,
    DirectoryInquiryTriageView,
    MyCredentialDetailView,
    MyCredentialsView,
    MyPracticeAreasView,
    MyProfessionalPreferenceView,
    MyProfessionalProfileView,
    MyProfessionalTypeView,
    PracticeAreaListView,
    ProfessionalTypeListView,
    PublicDirectoryListView,
    ServiceGuideDetailView,
    ServiceGuideListView,
)

urlpatterns = [
    path("types/", ProfessionalTypeListView.as_view(), name="professional-type-list"),
    path("practice-areas/", PracticeAreaListView.as_view(), name="practice-area-list"),
    path("services/", ServiceGuideListView.as_view(), name="service-guide-list"),
    path("services/<str:code>/", ServiceGuideDetailView.as_view(), name="service-guide-detail"),
    path("me/", MyProfessionalProfileView.as_view(), name="professional-me"),
    path("me/type/", MyProfessionalTypeView.as_view(), name="professional-me-type"),
    path(
        "me/practice-areas/", MyPracticeAreasView.as_view(), name="professional-me-practice-areas"
    ),
    path(
        "me/preferences/",
        MyProfessionalPreferenceView.as_view(),
        name="professional-me-preferences",
    ),
    path("me/credentials/", MyCredentialsView.as_view(), name="professional-me-credentials"),
    path(
        "me/credentials/<uuid:credential_id>/",
        MyCredentialDetailView.as_view(),
        name="professional-me-credential-detail",
    ),
    path("directory/", PublicDirectoryListView.as_view(), name="professional-directory"),
    path(
        "directory/<uuid:professional_id>/inquiries/",
        DirectoryInquiryCreateView.as_view(),
        name="professional-directory-inquiry-create",
    ),
    path("directory/inquiries/", DirectoryInquiryListView.as_view(), name="directory-inquiry-list"),
    path(
        "directory/inquiries/<uuid:inquiry_id>/accept/",
        DirectoryInquiryAcceptView.as_view(),
        name="directory-inquiry-accept",
    ),
    path(
        "directory/inquiries/<uuid:inquiry_id>/decline/",
        DirectoryInquiryDeclineView.as_view(),
        name="directory-inquiry-decline",
    ),
    path(
        "directory/inquiries/<uuid:inquiry_id>/conflicts/",
        DirectoryInquiryConflictsView.as_view(),
        name="directory-inquiry-conflicts",
    ),
    path(
        "directory/inquiries/<uuid:inquiry_id>/triage/",
        DirectoryInquiryTriageView.as_view(),
        name="directory-inquiry-triage",
    ),
]
