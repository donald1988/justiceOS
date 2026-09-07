from django.urls import path

from .views import JurisdictionListView

urlpatterns = [path("", JurisdictionListView.as_view(), name="jurisdiction-list")]
