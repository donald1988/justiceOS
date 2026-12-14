from django.urls import path

from . import views

urlpatterns = [
    path("firm/", views.FirmReportView.as_view(), name="insights-firm"),
    path("firm/activity/", views.FirmActivityView.as_view(), name="insights-firm-activity"),
    path("firm/export/<slug:kind>/", views.FirmExportView.as_view(), name="insights-firm-export"),
    path("me/", views.MyReportView.as_view(), name="insights-me"),
    path("me/activity/", views.MyActivityView.as_view(), name="insights-me-activity"),
    path("me/export/<slug:kind>/", views.MyExportView.as_view(), name="insights-me-export"),
    path("platform/", views.PlatformReportView.as_view(), name="insights-platform"),
    path(
        "platform/subscriptions/",
        views.PlatformSubscriptionsView.as_view(),
        name="insights-platform-subscriptions",
    ),
    path(
        "platform/activity/",
        views.PlatformActivityView.as_view(),
        name="insights-platform-activity",
    ),
    path(
        "platform/export/<slug:kind>/",
        views.PlatformExportView.as_view(),
        name="insights-platform-export",
    ),
]
