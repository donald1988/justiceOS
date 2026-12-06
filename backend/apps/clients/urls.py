from django.urls import path

from .views import (
    ClientAccountDetailView,
    ClientAccountPreviewView,
    ClientAccountsView,
    ClientDetailView,
    ClientFromCodeView,
    ClientListCreateView,
    ClientPortalInvitationAcceptView,
    ClientPortalInviteView,
)

urlpatterns = [
    path("", ClientListCreateView.as_view(), name="client-list-create"),
    path("from-code/", ClientFromCodeView.as_view(), name="client-from-code"),
    path("<uuid:client_id>/", ClientDetailView.as_view(), name="client-detail"),
    path("<uuid:client_id>/accounts/", ClientAccountsView.as_view(), name="client-accounts"),
    path(
        "<uuid:client_id>/accounts/preview/",
        ClientAccountPreviewView.as_view(),
        name="client-account-preview",
    ),
    path(
        "<uuid:client_id>/accounts/<uuid:access_id>/",
        ClientAccountDetailView.as_view(),
        name="client-account-detail",
    ),
    path(
        "<uuid:client_id>/portal-invitations/",
        ClientPortalInviteView.as_view(),
        name="client-portal-invite",
    ),
    path(
        "portal-invitations/accept/",
        ClientPortalInvitationAcceptView.as_view(),
        name="client-portal-invitation-accept",
    ),
]
