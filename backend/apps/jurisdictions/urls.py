from django.urls import path

from .views import CountryListView, CountryWaitlistView, JurisdictionListView, LanguageListView

urlpatterns = [
    path("", JurisdictionListView.as_view(), name="jurisdiction-list"),
    path("countries/", CountryListView.as_view(), name="country-list"),
    path("languages/", LanguageListView.as_view(), name="language-list"),
    path("waitlist/", CountryWaitlistView.as_view(), name="country-waitlist"),
]
