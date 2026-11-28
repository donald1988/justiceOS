from django.urls import path

from .views import (
    ActiveOrganizationView,
    DirectPermissionView,
    InvitationAcceptView,
    InvitationView,
    MyMembershipsView,
    OrganizationCreateView,
    RoleListView,
    TeamView,
)

urlpatterns = [
    path("", OrganizationCreateView.as_view(), name="organization-create"),
    path("memberships/", MyMembershipsView.as_view(), name="organization-memberships"),
    path("active/", ActiveOrganizationView.as_view(), name="organization-active"),
    path("invitations/", InvitationView.as_view(), name="organization-invite"),
    path(
        "invitations/accept/", InvitationAcceptView.as_view(), name="organization-invitation-accept"
    ),
    path("permissions/", DirectPermissionView.as_view(), name="organization-direct-permission"),
    path("roles/", RoleListView.as_view(), name="organization-roles"),
    path("team/", TeamView.as_view(), name="organization-team"),
]
