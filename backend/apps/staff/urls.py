from django.urls import path

from .views import ChargePaidView, ChargeWaiveView, FirmPlanView, TeamMemberView, TeamView

urlpatterns = [
    path("team/", TeamView.as_view(), name="staff-team"),
    path("team/<uuid:user_id>/", TeamMemberView.as_view(), name="staff-team-member"),
    path(
        "subscriptions/charges/<uuid:charge_id>/paid/",
        ChargePaidView.as_view(),
        name="staff-charge-paid",
    ),
    path(
        "subscriptions/charges/<uuid:charge_id>/waive/",
        ChargeWaiveView.as_view(),
        name="staff-charge-waive",
    ),
    path(
        "subscriptions/firms/<uuid:organization_id>/plan/",
        FirmPlanView.as_view(),
        name="staff-firm-plan",
    ),
]
