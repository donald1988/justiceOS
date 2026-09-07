import hashlib
import secrets
from datetime import timedelta

import pyotp
from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.auth import login, logout
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_audit_event
from apps.common.services import record_outbox_event

from .delivery import EmailDelivery, deliver_email
from .models import (
    EmailVerificationToken,
    LoginAttempt,
    MFAConfiguration,
    PasswordResetToken,
    RecoveryCode,
    User,
    UserProfile,
    UserSession,
)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _cipher() -> Fernet:
    return Fernet(settings.MFA_ENCRYPTION_KEY.encode())


def _request_ip(request) -> str | None:
    forwarded_for = request.headers.get("X-Forwarded-For", "")
    return forwarded_for.split(",")[0].strip() if forwarded_for else request.META.get("REMOTE_ADDR")


def record_login_attempt(
    *, request, email: str, user: User | None, succeeded: bool, reason: str = ""
) -> None:
    failures = LoginAttempt.objects.filter(
        email__iexact=email,
        succeeded=False,
        created_at__gte=timezone.now() - timedelta(minutes=15),
    ).count()
    suspicious = not succeeded and failures >= 4
    LoginAttempt.objects.create(
        email=email.lower(),
        user=user,
        ip_address=_request_ip(request),
        user_agent=request.headers.get("User-Agent", "")[:512],
        succeeded=succeeded,
        failure_reason=reason,
        is_suspicious=suspicious,
    )
    if suspicious:
        record_audit_event(
            action="auth.suspicious_login",
            resource_type="user",
            resource_id=user.id if user else None,
            actor_id=user.id if user else None,
            success=False,
            failure_reason=reason,
        )


@transaction.atomic
def register_user(
    *, email: str, password: str, first_name: str = "", last_name: str = ""
) -> tuple[User, str]:
    validate_password(password)
    user = User.objects.create_user(
        email=email, password=password, first_name=first_name, last_name=last_name
    )
    UserProfile.objects.create(user=user, display_name=f"{first_name} {last_name}".strip())
    raw_token = secrets.token_urlsafe(32)
    EmailVerificationToken.objects.create(
        user=user,
        token_hash=_hash_token(raw_token),
        expires_at=timezone.now() + timedelta(hours=24),
    )
    record_audit_event(
        action="user.registered", resource_type="user", resource_id=user.id, actor_id=user.id
    )
    record_outbox_event(
        event_type="user.registered",
        resource_type="user",
        resource_id=user.id,
        actor_id=user.id,
        payload={"user_id": str(user.id)},
    )
    deliver_email(
        EmailDelivery(
            recipient=user.email,
            subject="Verify your JusticeOS email",
            body=f"Use this verification token: {raw_token}",
        )
    )
    return user, raw_token


@transaction.atomic
def verify_email(*, token: str) -> User:
    verification = (
        EmailVerificationToken.objects.select_for_update()
        .select_related("user")
        .filter(token_hash=_hash_token(token), used_at__isnull=True, expires_at__gt=timezone.now())
        .first()
    )
    if verification is None:
        raise ValidationError("Verification token is invalid or expired.")
    verification.used_at = timezone.now()
    verification.save(update_fields=["used_at"])
    verification.user.is_email_verified = True
    verification.user.save(update_fields=["is_email_verified", "updated_at"])
    record_audit_event(
        action="user.email_verified",
        resource_type="user",
        resource_id=verification.user.id,
        actor_id=verification.user.id,
    )
    return verification.user


def create_password_reset(*, email: str) -> str | None:
    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if user is None:
        return None
    raw_token = secrets.token_urlsafe(32)
    PasswordResetToken.objects.create(
        user=user,
        token_hash=_hash_token(raw_token),
        expires_at=timezone.now() + timedelta(hours=1),
    )
    record_audit_event(
        action="user.password_reset_requested",
        resource_type="user",
        resource_id=user.id,
        actor_id=user.id,
    )
    deliver_email(
        EmailDelivery(
            recipient=user.email,
            subject="Reset your JusticeOS password",
            body=f"Use this password reset token: {raw_token}",
        )
    )
    return raw_token


@transaction.atomic
def reset_password(*, token: str, password: str) -> User:
    validate_password(password)
    reset = (
        PasswordResetToken.objects.select_for_update()
        .select_related("user")
        .filter(token_hash=_hash_token(token), used_at__isnull=True, expires_at__gt=timezone.now())
        .first()
    )
    if reset is None:
        raise ValidationError("Password reset token is invalid or expired.")
    reset.used_at = timezone.now()
    reset.save(update_fields=["used_at"])
    reset.user.set_password(password)
    reset.user.save(update_fields=["password", "updated_at"])
    UserSession.objects.filter(user=reset.user, revoked_at__isnull=True).update(
        revoked_at=timezone.now()
    )
    record_audit_event(
        action="user.password_reset_completed",
        resource_type="user",
        resource_id=reset.user.id,
        actor_id=reset.user.id,
    )
    return reset.user


def authenticate_session(*, request, user: User) -> UserSession:
    login(request, user)
    request.session.save()
    session_record, _ = UserSession.objects.update_or_create(
        session_key=request.session.session_key,
        defaults={
            "user": user,
            "ip_address": _request_ip(request),
            "user_agent": request.headers.get("User-Agent", "")[:512],
        },
    )
    record_audit_event(
        action="auth.login_succeeded", resource_type="user", resource_id=user.id, actor_id=user.id
    )
    return session_record


def revoke_session(*, request) -> None:
    if request.session.session_key:
        UserSession.objects.filter(
            session_key=request.session.session_key, revoked_at__isnull=True
        ).update(revoked_at=timezone.now())
    if request.user.is_authenticated:
        record_audit_event(
            action="auth.logout",
            resource_type="user",
            resource_id=request.user.id,
            actor_id=request.user.id,
        )
    logout(request)


@transaction.atomic
def begin_totp_enrollment(*, user: User) -> str:
    secret = pyotp.random_base32()
    encrypted_secret = _cipher().encrypt(secret.encode()).decode()
    MFAConfiguration.objects.update_or_create(
        user=user,
        defaults={
            "encrypted_totp_secret": encrypted_secret,
            "is_confirmed": False,
            "confirmed_at": None,
        },
    )
    return secret


@transaction.atomic
def confirm_totp_enrollment(*, user: User, code: str) -> list[str]:
    configuration = MFAConfiguration.objects.select_for_update().get(user=user)
    secret = _cipher().decrypt(configuration.encrypted_totp_secret.encode()).decode()
    if not pyotp.TOTP(secret).verify(code, valid_window=1):
        raise ValidationError("Invalid authenticator code.")
    configuration.is_confirmed = True
    configuration.confirmed_at = timezone.now()
    configuration.save(update_fields=["is_confirmed", "confirmed_at"])
    recovery_codes = [secrets.token_urlsafe(9) for _ in range(8)]
    RecoveryCode.objects.filter(user=user, used_at__isnull=True).delete()
    RecoveryCode.objects.bulk_create(
        [
            RecoveryCode(user=user, code_hash=make_password(recovery_code))
            for recovery_code in recovery_codes
        ]
    )
    record_audit_event(
        action="auth.mfa_enabled", resource_type="user", resource_id=user.id, actor_id=user.id
    )
    return recovery_codes


def verify_totp(*, user: User, code: str) -> bool:
    configuration = MFAConfiguration.objects.filter(user=user, is_confirmed=True).first()
    if configuration is None:
        return False
    secret = _cipher().decrypt(configuration.encrypted_totp_secret.encode()).decode()
    return pyotp.TOTP(secret).verify(code, valid_window=1)


@transaction.atomic
def use_recovery_code(*, user: User, code: str) -> bool:
    for recovery_code in RecoveryCode.objects.select_for_update().filter(
        user=user, used_at__isnull=True
    ):
        if check_password(code, recovery_code.code_hash):
            recovery_code.used_at = timezone.now()
            recovery_code.save(update_fields=["used_at"])
            record_audit_event(
                action="auth.recovery_code_used",
                resource_type="user",
                resource_id=user.id,
                actor_id=user.id,
            )
            return True
    return False
