from django.urls import path

from .views import (
    AIOutputApprovalView,
    MatterAskView,
    MatterJurisdictionView,
    MatterOutputListView,
)

urlpatterns = [
    path("matters/<uuid:matter_id>/ask/", MatterAskView.as_view(), name="ai-matter-ask"),
    path(
        "matters/<uuid:matter_id>/jurisdiction/",
        MatterJurisdictionView.as_view(),
        name="ai-matter-jurisdiction",
    ),
    path(
        "matters/<uuid:matter_id>/outputs/",
        MatterOutputListView.as_view(),
        name="ai-matter-outputs",
    ),
    path(
        "outputs/<uuid:output_id>/approve/",
        AIOutputApprovalView.as_view(),
        name="ai-output-approve",
    ),
]
