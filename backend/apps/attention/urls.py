from django.urls import path

from .views import NextBestActionListView

urlpatterns = [
    path("actions/", NextBestActionListView.as_view(), name="attention-action-list"),
]
