from django.urls import path

from .views import (
    EmergencyAccessDecisionView,
    EmergencyAccessRequestView,
    EthicalWallView,
    FirmPracticeAreaListView,
    MatterAssignmentView,
    MatterDetailView,
    MatterListCreateView,
    MatterMessageListView,
    MatterPermissionView,
    TemporaryAccessGrantView,
)

urlpatterns = [
    path("", MatterListCreateView.as_view(), name="matter-list-create"),
    path("practice-areas/", FirmPracticeAreaListView.as_view(), name="firm-practice-areas"),
    path("<uuid:matter_id>/", MatterDetailView.as_view(), name="matter-detail"),
    path("<uuid:matter_id>/messages/", MatterMessageListView.as_view(), name="matter-messages"),
    path("<uuid:matter_id>/assignments/", MatterAssignmentView.as_view(), name="matter-assignment"),
    path("<uuid:matter_id>/permissions/", MatterPermissionView.as_view(), name="matter-permission"),
    path("<uuid:matter_id>/ethical-wall/", EthicalWallView.as_view(), name="matter-ethical-wall"),
    path(
        "<uuid:matter_id>/temporary-access/",
        TemporaryAccessGrantView.as_view(),
        name="matter-temporary-access",
    ),
    path(
        "<uuid:matter_id>/emergency-access/",
        EmergencyAccessRequestView.as_view(),
        name="matter-emergency-access-request",
    ),
    path(
        "emergency-access/<uuid:request_id>/decide/",
        EmergencyAccessDecisionView.as_view(),
        name="matter-emergency-access-decide",
    ),
]
