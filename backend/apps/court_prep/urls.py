from django.urls import path

from .views import (
    CourtEventDetailView,
    CourtPreparationItemListCreateView,
    CourtPreparationItemToggleView,
    DeadlineApprovalView,
    MatterCourtEventListCreateView,
    MatterDeadlineListCreateView,
)

urlpatterns = [
    path(
        "matters/<uuid:matter_id>/court-events/",
        MatterCourtEventListCreateView.as_view(),
        name="court-event-list-create",
    ),
    path(
        "court-events/<uuid:event_id>/", CourtEventDetailView.as_view(), name="court-event-detail"
    ),
    path(
        "court-events/<uuid:event_id>/items/",
        CourtPreparationItemListCreateView.as_view(),
        name="court-prep-item-list-create",
    ),
    path(
        "items/<uuid:item_id>/toggle/",
        CourtPreparationItemToggleView.as_view(),
        name="court-prep-item-toggle",
    ),
    path(
        "matters/<uuid:matter_id>/deadlines/",
        MatterDeadlineListCreateView.as_view(),
        name="deadline-list-create",
    ),
    path(
        "deadlines/<uuid:deadline_id>/approve/",
        DeadlineApprovalView.as_view(),
        name="deadline-approve",
    ),
]
