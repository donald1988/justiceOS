from django.urls import path

from .views import (
    MyPracticeAreasView,
    MyProfessionalPreferenceView,
    MyProfessionalProfileView,
    MyProfessionalTypeView,
    PracticeAreaListView,
    ProfessionalTypeListView,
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
]
