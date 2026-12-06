from django.urls import path

from .views import (
    CsrfBootstrapView,
    EmailVerificationResendView,
    EmailVerificationView,
    LoginView,
    LogoutView,
    MFAConfirmationView,
    MFAEnrollmentView,
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    ProfileView,
    RegisterView,
    SessionView,
)

urlpatterns = [
    path("csrf/", CsrfBootstrapView.as_view(), name="csrf-bootstrap"),
    path("session/", SessionView.as_view(), name="session"),
    path("profile/", ProfileView.as_view(), name="profile"),
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("verify-email/", EmailVerificationView.as_view(), name="verify-email"),
    path(
        "verify-email/resend/",
        EmailVerificationResendView.as_view(),
        name="verify-email-resend",
    ),
    path("password-reset/", PasswordResetRequestView.as_view(), name="password-reset"),
    path(
        "password-reset/confirm/", PasswordResetConfirmView.as_view(), name="password-reset-confirm"
    ),
    path("password/change/", PasswordChangeView.as_view(), name="password-change"),
    path("mfa/enroll/", MFAEnrollmentView.as_view(), name="mfa-enroll"),
    path("mfa/confirm/", MFAConfirmationView.as_view(), name="mfa-confirm"),
]
