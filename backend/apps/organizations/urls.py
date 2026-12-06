from django.urls import path

from . import firm_admin_views as admin_views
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
    path("admin/overview/", admin_views.OverviewView.as_view(), name="firm-admin-overview"),
    path("admin/members/", admin_views.MemberListView.as_view(), name="firm-admin-members"),
    path(
        "admin/members/<uuid:membership_id>/",
        admin_views.MemberDetailView.as_view(),
        name="firm-admin-member",
    ),
    path(
        "admin/members/<uuid:membership_id>/<str:action>/",
        admin_views.MemberDetailView.as_view(),
        name="firm-admin-member-action",
    ),
    path(
        "admin/invitations/",
        admin_views.InvitationListView.as_view(),
        name="firm-admin-invitations",
    ),
    path(
        "admin/invitations/<uuid:invitation_id>/",
        admin_views.InvitationDetailView.as_view(),
        name="firm-admin-invitation",
    ),
    path("admin/roles/", admin_views.RoleAdminListView.as_view(), name="firm-admin-roles"),
    path(
        "admin/roles/<uuid:role_id>/",
        admin_views.RoleAdminDetailView.as_view(),
        name="firm-admin-role",
    ),
    path("admin/security/", admin_views.SecurityPolicyView.as_view(), name="firm-admin-security"),
    path("admin/compliance/", admin_views.ComplianceView.as_view(), name="firm-admin-compliance"),
]
