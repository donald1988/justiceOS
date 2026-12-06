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
from apps.common.emails import frontend_link, send_email
from apps.common.services import record_outbox_event
from apps.jurisdictions.services import (
    build_locale,
    default_ui_language,
    get_country,
    get_language,
)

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


def validate_timezone(value: str) -> str:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ValidationError(f"Unknown timezone: {value}.") from error
    return value


@transaction.atomic
def register_user(
    *,
    email: str,
    password: str,
    first_name: str = "",
    last_name: str = "",
    country: str = "",
    language: str = "",
    timezone_name: str = "",
) -> tuple[User, str]:
    validate_password(password)
    country_row = get_country(country)
    language_row = get_language(language) or default_ui_language(country_row)
    tz = (
        validate_timezone(timezone_name)
        if timezone_name
        else (country_row.default_timezone if country_row else "America/New_York")
    )
    user = User.objects.create_user(
        email=email, password=password, first_name=first_name, last_name=last_name
    )
    UserProfile.objects.create(
        user=user,
        display_name=f"{first_name} {last_name}".strip(),
        country=country_row,
        language=language_row,
        locale=build_locale(language_row, country_row),
        timezone=tz,
    )
    raw_token = secrets.token_urlsafe(32)
    EmailVerificationToken.objects.create(
        user=user,
        token_hash=_hash_token(raw_token),
        expires_at=timezone.now() + timedelta(hours=24),
    )
    record_audit_event(
        action="user.registered",
        resource_type="user",
        resource_id=user.id,
        actor_id=user.id,
        metadata={
            "country": country_row.code if country_row else "",
            "language": language_row.code,
        },
    )
    record_outbox_event(
        event_type="user.registered",
        resource_type="user",
        resource_id=user.id,
        actor_id=user.id,
        payload={"user_id": str(user.id)},
    )
    language_code = language_row.code
    transaction.on_commit(
        lambda: send_email(
            key="account.verify",
            user=user,
            language=language_code,
            link=frontend_link("/verify-email", token=raw_token),
        )
    )
    return user, raw_token


def get_or_create_profile(user: User) -> UserProfile:
    profile, _ = UserProfile.objects.select_related("country", "language").get_or_create(
        user=user, defaults={"display_name": f"{user.first_name} {user.last_name}".strip()}
    )
    return profile


@transaction.atomic
def clean_search_preferences(raw: dict) -> dict:
    """Keeps only known keys whose values exist and are consistent with the chosen country."""
    from apps.jurisdictions.models import AdministrativeDivision, City
    from apps.professionals.models import PracticeArea

    if not raw:
        return {}
    country = get_country(str(raw.get("country") or "")) if raw.get("country") else None
    cleaned: dict = {}
    if country is not None:
        cleaned["country"] = country.code
        divisions = raw.get("divisions") or {}
        if isinstance(divisions, dict):
            valid = {
                str(division.id): division.level
                for division in AdministrativeDivision.objects.filter(
                    country=country, id__in=[str(v) for v in divisions.values()][:5]
                )
            }
            cleaned["divisions"] = {level: division_id for division_id, level in valid.items()}
        if city_id := raw.get("city"):
            if City.objects.filter(id=str(city_id), country=country).exists():
                cleaned["city"] = str(city_id)
    if area := raw.get("practice_area"):
        if PracticeArea.objects.filter(code=str(area), is_active=True).exists():
            cleaned["practice_area"] = str(area)
    if (kind := raw.get("kind")) in ("all", "professionals", "firms"):
        cleaned["kind"] = kind
    return cleaned


def update_user_profile(
    *,
    user: User,
    country: str | None = None,
    language: str | None = None,
    timezone_name: str | None = None,
    display_name: str | None = None,
    search_preferences: dict | None = None,
) -> UserProfile:
    profile = get_or_create_profile(user)
    changed: list[str] = []
    if search_preferences is not None:
        profile.search_preferences = clean_search_preferences(search_preferences)
        changed.append("search_preferences")
    if country is not None:
        profile.country = get_country(country) if country else None
        changed.append("country")
    if language is not None:
        profile.language = get_language(language) or default_ui_language(profile.country)
        changed.append("language")
    if timezone_name is not None:
        profile.timezone = validate_timezone(timezone_name)
        changed.append("timezone")
    if display_name is not None:
        profile.display_name = display_name.strip()
        changed.append("display_name")
    if {"country", "language"} & set(changed):
        profile.locale = build_locale(profile.language, profile.country)
        changed.append("locale")
    if changed:
        profile.save(update_fields=[*changed, "updated_at"])
        record_audit_event(
            action="user.profile_updated",
            resource_type="user",
            resource_id=user.id,
            actor_id=user.id,
            metadata={"fields": changed},
        )
    return profile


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
    send_email(
        key="account.password_reset",
        user=user,
        link=frontend_link("/set-password", token=raw_token),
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


@transaction.atomic
def change_password(*, request, current_password: str, new_password: str) -> User:
    """The signed-in user replaces their password (required after an admin-set temporary one).
    Other sessions are ended; this one stays signed in."""
    from django.contrib.auth import update_session_auth_hash

    user = request.user
    if not user.check_password(current_password):
        raise ValidationError("Your current password is not correct.")
    if current_password == new_password:
        raise ValidationError("Choose a password different from the current one.")
    validate_password(new_password, user=user)
    user.set_password(new_password)
    user.must_change_password = False
    user.save(update_fields=["password", "must_change_password", "updated_at"])
    old_key = request.session.session_key
    update_session_auth_hash(request, user)
    new_key = request.session.session_key
    UserSession.objects.filter(session_key=old_key).update(session_key=new_key)
    UserSession.objects.filter(user=user, revoked_at__isnull=True).exclude(
        session_key=new_key
    ).update(revoked_at=timezone.now())
    record_audit_event(
        action="user.password_changed", resource_type="user", resource_id=user.id, actor_id=user.id
    )
    return user


def resend_email_verification(*, user: User) -> str | None:
    """New 24-hour link for a signed-in, unverified user; earlier links stop working.
    Returns the raw token (None when already verified)."""
    if user.is_email_verified:
        return None
    EmailVerificationToken.objects.filter(user=user, used_at__isnull=True).update(
        expires_at=timezone.now()
    )
    raw_token = secrets.token_urlsafe(32)
    EmailVerificationToken.objects.create(
        user=user,
        token_hash=_hash_token(raw_token),
        expires_at=timezone.now() + timedelta(hours=24),
    )
    record_audit_event(
        action="user.email_verification_resent",
        resource_type="user",
        resource_id=user.id,
        actor_id=user.id,
    )
    send_email(
        key="account.verify",
        user=user,
        link=frontend_link("/verify-email", token=raw_token),
    )
    return raw_token


def require_verified_email(user) -> None:
    """Joining a firm or a client file is tied to an email address, so it must be proven."""
    if not user.is_email_verified:
        raise ValidationError(
            "Confirm your email address first: open the link we sent you, or ask for a new one."
        )
