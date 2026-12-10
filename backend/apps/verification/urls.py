from django.urls import path

from . import views

urlpatterns = [
    path("me/", views.MyVerificationView.as_view(), name="verification-me"),
    path("me/identity/", views.MyIdentityView.as_view(), name="verification-identity"),
    path(
        "me/credentials/<uuid:credential_id>/evidence/",
        views.MyCredentialEvidenceView.as_view(),
        name="verification-credential-evidence",
    ),
    path("firm/", views.FirmVerificationView.as_view(), name="verification-firm"),
    path("rules/<str:code>/", views.RuleView.as_view(), name="verification-rule"),
    path("staff/queue/", views.StaffQueueView.as_view(), name="verification-staff-queue"),
    path(
        "staff/lawyers/<uuid:profile_id>/",
        views.StaffDossierView.as_view(),
        name="verification-staff-dossier",
    ),
    path(
        "staff/identities/<uuid:identity_id>/review/",
        views.StaffIdentityReviewView.as_view(),
        name="verification-staff-identity-review",
    ),
    path(
        "staff/credentials/<uuid:credential_id>/check/",
        views.StaffCredentialCheckView.as_view(),
        name="verification-staff-credential-check",
    ),
    path(
        "staff/firms/<uuid:firm_id>/review/",
        views.StaffFirmReviewView.as_view(),
        name="verification-staff-firm-review",
    ),
    path(
        "staff/flags/<uuid:flag_id>/resolve/",
        views.StaffFlagResolveView.as_view(),
        name="verification-staff-flag-resolve",
    ),
    path(
        "staff/evidence/<uuid:file_id>/",
        views.StaffEvidenceView.as_view(),
        name="verification-staff-evidence",
    ),
]
