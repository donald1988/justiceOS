from django.urls import path

from .views import (
    DirectoryInquiryAcceptView,
    DirectoryInquiryCreateView,
    DirectoryInquiryListView,
    MyPracticeAreasView,
    MyProfessionalPreferenceView,
    MyProfessionalProfileView,
    MyProfessionalTypeView,
    PracticeAreaListView,
    ProfessionalTypeListView,
    PublicDirectoryListView,
)

urlpatterns = [
    path("types/", ProfessionalTypeListView.as_view(), name="professional-type-list"),
    path("practice-areas/", PracticeAreaListView.as_view(), name="practice-area-list"),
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
]
