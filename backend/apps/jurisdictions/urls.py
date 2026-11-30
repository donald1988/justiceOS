from django.urls import path

from .views import (
    CityDetailView,
    CityListView,
    CountryListView,
    CountryWaitlistView,
    DivisionListView,
    JurisdictionListView,
    LanguageListView,
)

urlpatterns = [
    path("", JurisdictionListView.as_view(), name="jurisdiction-list"),
    path("countries/", CountryListView.as_view(), name="country-list"),
    path("languages/", LanguageListView.as_view(), name="language-list"),
    path("waitlist/", CountryWaitlistView.as_view(), name="country-waitlist"),
    path("divisions/", DivisionListView.as_view(), name="division-list"),
    path("cities/", CityListView.as_view(), name="city-list"),
    path("cities/<uuid:city_id>/", CityDetailView.as_view(), name="city-detail"),
]
