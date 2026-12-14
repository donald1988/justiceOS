"""Helpers for tests and demo data: take a lawyer through every verification step.

They use the real services wherever a step has one (licence checks, re-evaluation), so the
result is exactly what a reviewer would have produced. Never call these from product code.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.accounts.models import MFAConfiguration
from apps.jurisdictions.models import Country, Jurisdiction
from apps.professionals.models import ProfessionalCredential

from . import evidence, services
from .models import CredentialCheck, IdentityVerification


def verification_reviewer():
    User = get_user_model()
    reviewer = User.objects.filter(email="verification-reviewer@justiceos.test").first()
    if reviewer is None:
        reviewer = User.objects.create_user(
            "verification-reviewer@justiceos.test",
            None,
            first_name="Verification",
            last_name="Reviewer",
        )
    from apps.staff.services import set_roles

    set_roles(reviewer, {"verification_reviewer"})
    return reviewer


def complete_identity_and_security(user, *, with_mfa: bool | None = None) -> None:
    """Email confirmed, an approved ID check, and MFA when the settings ask for it."""
    if not user.is_email_verified:
        type(user).objects.filter(pk=user.pk).update(is_email_verified=True)
        user.is_email_verified = True
    if with_mfa if with_mfa is not None else services.mfa_required():
        MFAConfiguration.objects.update_or_create(
            user=user, defaults={"encrypted_totp_secret": "test", "is_confirmed": True}
        )
    if not services.identity_is_valid(services.latest_identity(user)):
        IdentityVerification.objects.create(
            user=user,
            status=IdentityVerification.Status.VERIFIED,
            legal_first_name=user.first_name or "Test",
            legal_last_name=user.last_name or "Lawyer",
            date_of_birth=timezone.localdate() - timedelta(days=365 * 40),
            document_type=IdentityVerification.DocumentType.PASSPORT,
            issuing_country=Country.objects.filter(code="US").first() or Country.objects.first(),
            document_number_last4="0000",
            document_number_hash=evidence.keyed_hash(f"TEST-{user.pk}"),
            document_expires_at=timezone.localdate() + timedelta(days=3650),
            check_document_authentic=True,
            check_name_matches=True,
            check_selfie_matches=True,
            reviewed_at=timezone.now(),
            reviewed_by=verification_reviewer(),
        )


def confirm_licence(credential: ProfessionalCredential, *, note: str = "Test data") -> None:
    services.record_credential_check(
        credential=credential,
        reviewer=verification_reviewer(),
        method=CredentialCheck.Method.REGISTRY_SEARCH,
        outcome=CredentialCheck.Outcome.CONFIRMED,
        practicing_status=ProfessionalCredential.PracticingStatus.ACTIVE,
        name_matches=True,
        authority=credential.issuing_authority or "Test register",
        source_reference=note,
    )


def verify_lawyer(profile, *, licence_code: str | None = None, with_mfa: bool | None = None):
    """Make `profile` a fully verified lawyer. Adds a confirmed licence when it has none."""
    complete_identity_and_security(profile.user, with_mfa=with_mfa)
    has_licence = any(services.licence_is_valid(c) for c in profile.credentials.all())
    if not has_licence:
        jurisdiction = (
            Jurisdiction.objects.filter(code=licence_code).first() if licence_code else None
        )
        credential = ProfessionalCredential.objects.create(
            legal_professional=profile,
            jurisdiction=jurisdiction,
            jurisdiction_label=jurisdiction.display_name if jurisdiction else "New York",
            identifier=f"TEST-{str(profile.pk)[:8]}",
        )
        confirm_licence(credential)
    services.refresh_verification(profile, notify=False)
    profile.refresh_from_db()
    return profile
