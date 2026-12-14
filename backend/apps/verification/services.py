"""The rules that decide whether a lawyer is verified, and every action that can change it.

A lawyer is VERIFIED only when all of these hold at the same time:

1. their email address is confirmed;
2. multi-factor authentication is on (settings.VERIFICATION_REQUIRE_MFA);
3. their newest ID check was approved and the ID has not expired;
4. at least one licence was confirmed with the official register or the issuer, shows an
   active practising status, has not expired and is not overdue for its periodic re-check;
5. no blocking flag is open.

Uploaded documents support a review; they never verify anything on their own. Only
refresh_verification writes LegalProfessional.verification_status.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import MFAConfiguration
from apps.audit.services import record_audit_event
from apps.professionals.models import LegalProfessional, ProfessionalCredential

from . import evidence, rules
from .models import (
    CredentialCheck,
    EvidenceFile,
    FirmVerification,
    IdentityVerification,
    VerificationFlag,
)

Status = LegalProfessional.VerificationStatus
Practicing = ProfessionalCredential.PracticingStatus
# Practising statuses that still allow legal work (a restriction is shown, not blocking).
PRACTISING = {Practicing.ACTIVE, Practicing.RESTRICTED}
MIN_AGE_YEARS = 18


def _require_staff(user) -> None:
    from apps.staff.roles import can_review_verifications

    if not can_review_verifications(user):
        raise PermissionError("Only JusticeOS verification staff can do this.")


def _today() -> date:
    return timezone.localdate()


def mfa_required() -> bool:
    return bool(getattr(settings, "VERIFICATION_REQUIRE_MFA", True))


def has_mfa(user) -> bool:
    return MFAConfiguration.objects.filter(user=user, is_confirmed=True).exists()


def latest_identity(user) -> IdentityVerification | None:
    return IdentityVerification.objects.filter(user=user).order_by("-submitted_at").first()


def identity_is_valid(identity: IdentityVerification | None, today: date | None = None) -> bool:
    if identity is None or identity.status != IdentityVerification.Status.VERIFIED:
        return False
    expires = identity.document_expires_at
    return expires is None or expires >= (today or _today())


def recheck_deadline(credential: ProfessionalCredential) -> date | None:
    """The last day the licence still counts without its periodic re-check."""
    if credential.next_check_due is None:
        return None
    rule = rules.rule_for(credential.jurisdiction)
    return credential.next_check_due + timedelta(days=rule.grace_days if rule else 30)


def licence_is_valid(credential: ProfessionalCredential, today: date | None = None) -> bool:
    today = today or _today()
    if credential.status != ProfessionalCredential.Status.VERIFIED:
        return False
    if credential.practicing_status not in PRACTISING:
        return False
    if credential.expires_at is not None and credential.expires_at < today:
        return False
    deadline = recheck_deadline(credential)
    return deadline is None or today <= deadline


# --- assessment --------------------------------------------------------------------------------


@dataclass
class Step:
    key: str  # email | mfa | identity | licence | review
    state: str  # done | pending | action | problem
    reason: str = ""  # machine-readable detail the UI translates
    due: date | None = None


@dataclass
class Assessment:
    status: str
    steps: list[Step] = field(default_factory=list)

    @property
    def is_verified(self) -> bool:
        return self.status == Status.VERIFIED


def _identity_step(user, today) -> Step:
    identity = latest_identity(user)
    if identity is None:
        return Step("identity", "action", "not_started")
    if identity_is_valid(identity, today):
        return Step("identity", "done", due=identity.document_expires_at)
    if identity.status == IdentityVerification.Status.SUBMITTED:
        return Step("identity", "pending", "in_review")
    if identity.status == IdentityVerification.Status.REJECTED:
        return Step("identity", "problem", "rejected")
    return Step("identity", "action", "expired")


def _licence_step(profile, today) -> Step:
    credentials = list(profile.credentials.select_related("jurisdiction"))
    if not credentials:
        return Step("licence", "action", "not_started")
    valid = [c for c in credentials if licence_is_valid(c, today)]
    if valid:
        due = min((c.next_check_due for c in valid if c.next_check_due), default=None)
        return Step("licence", "done", due=due)
    if any(c.status == ProfessionalCredential.Status.PENDING for c in credentials):
        return Step("licence", "pending", "in_review")
    if any(c.status == ProfessionalCredential.Status.SUSPENDED for c in credentials):
        return Step("licence", "problem", "not_practising")
    if all(c.status == ProfessionalCredential.Status.REJECTED for c in credentials):
        return Step("licence", "problem", "rejected")
    if any(c.expires_at and c.expires_at < today for c in credentials):
        return Step("licence", "problem", "expired")
    return Step("licence", "problem", "recheck_overdue")


def open_blocking_flags(profile):
    """Open blocking flags about this person (ID, name) or about this firm profile; flags
    about the same person's profile at another firm do not block this one."""
    return VerificationFlag.objects.filter(
        Q(legal_professional__isnull=True) | Q(legal_professional=profile),
        user_id=profile.user_id,
        severity=VerificationFlag.Severity.BLOCKING,
        resolved_at__isnull=True,
    )


def assess(profile: LegalProfessional, today: date | None = None) -> Assessment:
    today = today or _today()
    user = profile.user
    steps = [
        Step("email", "done" if user.is_email_verified else "action"),
        Step("mfa", "done" if not mfa_required() or has_mfa(user) else "action"),
        _identity_step(user, today),
        _licence_step(profile, today),
    ]
    blocking = open_blocking_flags(profile).exists()
    steps.append(
        Step("review", "problem" if blocking else "done", "open_flags" if blocking else "")
    )

    if all(step.state == "done" for step in steps):
        return Assessment(Status.VERIFIED, steps)

    by_key = {step.key: step for step in steps}
    grace = profile.verification_grace_until
    was_verified = profile.verified_since is not None
    # A lawyer verified before a requirement existed keeps working while they complete it,
    # as long as the licence itself is fine and nothing blocking is open.
    if (
        was_verified
        and grace is not None
        and today <= grace
        and by_key["licence"].state == "done"
        and not blocking
    ):
        for step in steps:
            if step.state != "done":
                step.due = grace
        return Assessment(Status.VERIFIED, steps)
    if was_verified:
        return Assessment(Status.SUSPENDED, steps)
    if by_key["identity"].reason == "rejected" or by_key["licence"].reason == "rejected":
        return Assessment(Status.REJECTED, steps)
    if blocking or any(step.state == "pending" for step in steps):
        return Assessment(Status.UNDER_REVIEW, steps)
    return Assessment(Status.PENDING, steps)


STATUS_LABELS = {
    "en": {
        "PENDING": "Pending verification",
        "UNDER_REVIEW": "Under review",
        "VERIFIED": "Verified",
        "SUSPENDED": "Restricted or suspended",
        "REJECTED": "Rejected",
    },
    "fr": {
        "PENDING": "Vérification en attente",
        "UNDER_REVIEW": "En cours d'examen",
        "VERIFIED": "Vérifié",
        "SUSPENDED": "Restreint ou suspendu",
        "REJECTED": "Refusé",
    },
    "es": {
        "PENDING": "Verificación pendiente",
        "UNDER_REVIEW": "En revisión",
        "VERIFIED": "Verificado",
        "SUSPENDED": "Restringido o suspendido",
        "REJECTED": "Rechazado",
    },
}


NOTIFY_ON = {Status.VERIFIED, Status.SUSPENDED, Status.REJECTED}


def _notify_status(profile: LegalProfessional, status: str) -> None:
    from apps.common.emails import frontend_link, language_for_user, send_email
    from apps.notifications.services import notify_users

    notify_users(
        user_ids=[profile.user_id],
        organization_id=profile.organization_id,
        kind="VERIFICATION_STATUS",
        params={"status": status},
        title=f"Your verification status is now: {Status(status).label}",
        body="",
        link="/verification",
        resource_type="legal_professional",
        resource_id=profile.id,
    )
    language = language_for_user(profile.user)
    send_email(
        key="verification.status_changed",
        user=profile.user,
        language=language,
        status=STATUS_LABELS.get(language, STATUS_LABELS["en"])[status],
        link=frontend_link("/verification"),
    )


def refresh_verification(profile: LegalProfessional, *, notify: bool = True) -> Assessment:
    """Re-evaluates the lawyer and stores the result. Safe to call any time."""
    result = assess(profile)
    now = timezone.now()
    previous = profile.verification_status
    profile.verification_checked_at = now
    fields = ["verification_checked_at"]
    if result.status != previous:
        profile.verification_status = result.status
        fields.append("verification_status")
        if result.status == Status.VERIFIED and profile.verified_since is None:
            profile.verified_since = now
            fields.append("verified_since")
        if result.status == Status.REJECTED:
            profile.verified_since = None
            fields.append("verified_since")
    LegalProfessional.objects.filter(pk=profile.pk).update(
        **{name: getattr(profile, name) for name in fields}
    )
    if result.status != previous:
        record_audit_event(
            action="verification.status_changed",
            resource_type="legal_professional",
            resource_id=profile.id,
            organization_id=profile.organization_id,
            metadata={"from": previous, "to": result.status},
        )
        # Tell the lawyer when something happened to them; moving between "pending" and
        # "under review" is the result of their own submission, so it stays quiet.
        meaningful = result.status in NOTIFY_ON or previous == Status.VERIFIED
        if notify and meaningful:
            _notify_status(profile, result.status)
    return result


def refresh_user(user, *, notify: bool = True) -> None:
    for profile in LegalProfessional.objects.filter(user=user).select_related("user"):
        refresh_verification(profile, notify=notify)


def is_verified(profile: LegalProfessional | None) -> bool:
    return profile is not None and profile.verification_status == Status.VERIFIED


def require_verified(profile: LegalProfessional | None, action: str) -> None:
    """Raise unless the lawyer may offer professional services right now."""
    if not is_verified(profile):
        raise ValidationError(
            f"This lawyer cannot {action} until their identity and licence are verified."
        )


# --- flags -------------------------------------------------------------------------------------


def open_flag(*, kind, severity, user, legal_professional=None, credential=None, detail=""):
    """Raise a flag once: an open flag of the same kind for the same subject is reused."""
    existing = VerificationFlag.objects.filter(
        kind=kind,
        user=user,
        credential=credential,
        legal_professional=legal_professional,
        resolved_at__isnull=True,
    ).first()
    if existing is not None:
        return existing
    flag = VerificationFlag.objects.create(
        kind=kind,
        severity=severity,
        user=user,
        legal_professional=legal_professional,
        credential=credential,
        detail=detail[:500],
    )
    record_audit_event(
        action="verification.flag_raised",
        resource_type="verification_flag",
        resource_id=flag.id,
        metadata={"kind": kind, "severity": severity},
    )
    return flag


def close_flags(*, resolved_by=None, note: str = "", **filters) -> int:
    return VerificationFlag.objects.filter(resolved_at__isnull=True, **filters).update(
        resolved_at=timezone.now(), resolved_by=resolved_by, resolution_note=note[:500]
    )


@transaction.atomic
def resolve_flag(*, flag: VerificationFlag, reviewer, note: str) -> VerificationFlag:
    _require_staff(reviewer)
    if not note.strip():
        raise ValidationError("Say how the flag was resolved.")
    if flag.resolved_at is not None:
        raise ValidationError("This flag is already resolved.")
    flag.resolved_at = timezone.now()
    flag.resolved_by = reviewer
    flag.resolution_note = note.strip()[:500]
    flag.save(update_fields=["resolved_at", "resolved_by", "resolution_note"])
    record_audit_event(
        action="verification.flag_resolved",
        resource_type="verification_flag",
        resource_id=flag.id,
        actor_id=reviewer.id,
        metadata={"kind": flag.kind},
    )
    refresh_user(flag.user)
    return flag


def _years_between(start: date, end: date) -> int:
    return end.year - start.year - ((end.month, end.day) < (start.month, start.day))


# --- identity ----------------------------------------------------------------------------------


def selfie_required_for(user) -> bool:
    """A selfie is asked for unless every licensing jurisdiction's rule turns it off."""
    credentials = ProfessionalCredential.objects.filter(
        legal_professional__user=user
    ).select_related("jurisdiction")
    found = [rules.rule_for(c.jurisdiction) for c in credentials]
    found = [rule for rule in found if rule is not None]
    if not found:
        default = rules.rule_for(None)
        return default.requires_selfie if default else True
    return any(rule.requires_selfie for rule in found)


@transaction.atomic
def submit_identity(
    *,
    user,
    legal_first_name: str,
    legal_last_name: str,
    date_of_birth: date,
    document_type: str,
    issuing_country,
    document_number: str,
    document_expires_at: date | None,
    front,
    back=None,
    selfie=None,
    ip_address: str | None = None,
) -> IdentityVerification:
    today = _today()
    if IdentityVerification.objects.filter(
        user=user, status=IdentityVerification.Status.SUBMITTED
    ).exists():
        raise ValidationError("Your ID is already waiting for review.")
    if document_expires_at is not None and document_expires_at < today:
        raise ValidationError("This ID has expired. Use a valid one.")
    if _years_between(date_of_birth, today) < MIN_AGE_YEARS:
        raise ValidationError("Check the date of birth.")
    number = "".join(ch for ch in document_number if ch.isalnum())
    if len(number) < 5:
        raise ValidationError("Enter the full document number.")
    needs_selfie = selfie_required_for(user)
    if needs_selfie and selfie is None:
        raise ValidationError("Add a selfie: your licensing authority's rules ask for one.")

    number_hash = evidence.keyed_hash(number)
    identity = IdentityVerification.objects.create(
        user=user,
        legal_first_name=legal_first_name.strip(),
        legal_last_name=legal_last_name.strip(),
        date_of_birth=date_of_birth,
        document_type=document_type,
        issuing_country=issuing_country,
        document_number_last4=number[-4:],
        document_number_hash=number_hash,
        document_expires_at=document_expires_at,
        selfie_required=needs_selfie,
    )
    kinds = [(front, EvidenceFile.Kind.ID_FRONT), (back, EvidenceFile.Kind.ID_BACK)]
    for upload, kind in kinds:
        if upload is not None:
            evidence.store_evidence(
                upload=upload, kind=kind, uploaded_by=user, allow_pdf=True, identity=identity
            )
    if selfie is not None:
        evidence.store_evidence(
            upload=selfie,
            kind=EvidenceFile.Kind.SELFIE,
            uploaded_by=user,
            allow_pdf=False,
            identity=identity,
        )

    reused = (
        IdentityVerification.objects.filter(document_number_hash=number_hash)
        .exclude(user=user)
        .exclude(status=IdentityVerification.Status.REJECTED)
        .exists()
    )
    if reused:
        open_flag(
            kind=VerificationFlag.Kind.DUPLICATE_IDENTITY,
            severity=VerificationFlag.Severity.BLOCKING,
            user=user,
            detail="The same ID document number was used by another account.",
        )
    record_audit_event(
        action="verification.identity_submitted",
        resource_type="identity_verification",
        resource_id=identity.id,
        actor_id=user.id,
        sensitivity="RESTRICTED",
        metadata={"document_type": document_type, "ip": ip_address or ""},
    )
    refresh_user(user)
    return identity


@transaction.atomic
def review_identity(
    *,
    identity: IdentityVerification,
    reviewer,
    approve: bool,
    note: str = "",
    document_authentic: bool | None = None,
    name_matches: bool | None = None,
    selfie_matches: bool | None = None,
) -> IdentityVerification:
    _require_staff(reviewer)
    if reviewer.id == identity.user_id:
        raise PermissionError("You cannot review your own identity.")
    if identity.status != IdentityVerification.Status.SUBMITTED:
        raise ValidationError("Only an ID waiting for review can be decided.")
    for name, value in (
        ("check_document_authentic", document_authentic),
        ("check_name_matches", name_matches),
        ("check_selfie_matches", selfie_matches),
    ):
        if value is not None:
            setattr(identity, name, value)
    if approve:
        missing = []
        if not identity.check_document_authentic:
            missing.append("the document is authentic")
        if not identity.check_name_matches:
            missing.append("the name matches")
        if identity.selfie_required and not identity.check_selfie_matches:
            missing.append("the selfie matches")
        if missing:
            raise ValidationError("Before approving, confirm that " + ", ".join(missing) + ".")
    elif not note.strip():
        raise ValidationError("Say why the ID was rejected; the lawyer will see it.")

    identity.status = (
        IdentityVerification.Status.VERIFIED if approve else IdentityVerification.Status.REJECTED
    )
    identity.reviewed_by = reviewer
    identity.reviewed_at = timezone.now()
    identity.review_note = note.strip()[:500]
    identity.save()
    if approve:
        # A fresh ID check settles an earlier name change.
        close_flags(
            user=identity.user,
            kind=VerificationFlag.Kind.NAME_CHANGED,
            resolved_by=reviewer,
            note="New ID check approved.",
        )
        close_flags(user=identity.user, kind=VerificationFlag.Kind.IDENTITY_EXPIRED)
    record_audit_event(
        action="verification.identity_approved" if approve else "verification.identity_rejected",
        resource_type="identity_verification",
        resource_id=identity.id,
        actor_id=reviewer.id,
        sensitivity="RESTRICTED",
    )
    refresh_user(identity.user)
    return identity


# --- licences ----------------------------------------------------------------------------------


def _normalized(identifier: str) -> str:
    return "".join(ch for ch in identifier.upper() if ch.isalnum())


def screen_new_credential(credential: ProfessionalCredential) -> None:
    """Run as soon as a lawyer claims a licence: format check and duplicate check."""
    profile = credential.legal_professional
    problem = rules.identifier_problem(
        rules.rule_for(credential.jurisdiction), credential.identifier
    )
    if problem:
        open_flag(
            kind=VerificationFlag.Kind.IDENTIFIER_FORMAT,
            severity=VerificationFlag.Severity.WARNING,
            user=profile.user,
            legal_professional=profile,
            credential=credential,
            detail=problem,
        )
    target = _normalized(credential.identifier)
    others = (
        ProfessionalCredential.objects.filter(
            jurisdiction=credential.jurisdiction,
            jurisdiction_label__iexact=credential.jurisdiction_label,
        )
        if credential.jurisdiction_id is None
        else ProfessionalCredential.objects.filter(jurisdiction=credential.jurisdiction)
    )
    others = others.exclude(legal_professional__user_id=profile.user_id).exclude(
        status=ProfessionalCredential.Status.REJECTED
    )
    if target and any(_normalized(o.identifier) == target for o in others.only("identifier")):
        open_flag(
            kind=VerificationFlag.Kind.DUPLICATE_LICENCE,
            severity=VerificationFlag.Severity.BLOCKING,
            user=profile.user,
            legal_professional=profile,
            credential=credential,
            detail="Another account already claims this licence number.",
        )
    refresh_verification(profile)


def add_credential_evidence(*, credential, upload, kind: str, uploaded_by) -> EvidenceFile:
    allowed = {
        EvidenceFile.Kind.ADMISSION_CERTIFICATE,
        EvidenceFile.Kind.GOOD_STANDING,
        EvidenceFile.Kind.PRACTICE_CERTIFICATE,
        EvidenceFile.Kind.OTHER,
    }
    if kind not in allowed:
        raise ValidationError("Choose what this document is.")
    if credential.evidence_files.filter(purged_at__isnull=True).count() >= 10:
        raise ValidationError("A licence can have at most 10 supporting documents.")
    file = evidence.store_evidence(
        upload=upload, kind=kind, uploaded_by=uploaded_by, credential=credential
    )
    record_audit_event(
        action="verification.credential_evidence_added",
        resource_type="professional_credential",
        resource_id=credential.id,
        organization_id=credential.legal_professional.organization_id,
        actor_id=uploaded_by.id,
        metadata={"kind": kind},
    )
    return file


@transaction.atomic
def record_credential_check(
    *,
    credential: ProfessionalCredential,
    reviewer,
    method: str,
    outcome: str,
    practicing_status: str,
    name_matches: bool,
    authority: str,
    source_reference: str,
    disciplinary_notes: str = "",
) -> CredentialCheck:
    """Store what the official source said and apply it to the licence.

    `reviewer` is a staff user, or None for an automated register lookup."""
    if method == CredentialCheck.Method.AUTOMATED:
        if reviewer is not None:
            _require_staff(reviewer)
    else:
        _require_staff(reviewer)
    profile = credential.legal_professional
    if reviewer is not None and reviewer.id == profile.user_id:
        raise PermissionError("You cannot verify your own licence.")
    if not authority.strip() or not source_reference.strip():
        raise ValidationError("Record who confirmed the licence and where (URL or reference).")

    check = CredentialCheck.objects.create(
        credential=credential,
        method=method,
        outcome=outcome,
        practicing_status=practicing_status,
        name_matches=name_matches,
        authority=authority.strip()[:255],
        source_reference=source_reference.strip()[:500],
        disciplinary_notes=disciplinary_notes.strip(),
        checked_by=reviewer,
    )
    now = timezone.now()
    rule = rules.rule_for(credential.jurisdiction)
    confirmed = outcome == CredentialCheck.Outcome.CONFIRMED and name_matches
    was_verified = credential.status == ProfessionalCredential.Status.VERIFIED
    S = ProfessionalCredential.Status

    credential.practicing_status = practicing_status
    credential.last_checked_at = now
    if confirmed and practicing_status in PRACTISING:
        credential.status = S.VERIFIED
        if not was_verified:
            credential.verified_at = now
        credential.verified_by = reviewer
        recheck_days = rule.recheck_every_days if rule else rules.DEFAULT_RECHECK_DAYS
        credential.next_check_due = timezone.localdate() + timedelta(days=recheck_days)
        close_flags(
            credential=credential,
            kind__in=[VerificationFlag.Kind.RECHECK_DUE, VerificationFlag.Kind.RECHECK_OVERDUE],
            resolved_by=reviewer,
            note="Licence re-checked.",
        )
    elif confirmed:
        credential.status = S.SUSPENDED
    else:
        credential.status = S.SUSPENDED if was_verified else S.REJECTED
    credential.review_note = (disciplinary_notes or credential.review_note)[:500]
    credential.save()

    if practicing_status != Practicing.ACTIVE or disciplinary_notes.strip():
        open_flag(
            kind=VerificationFlag.Kind.REGISTRY_RESTRICTION,
            severity=VerificationFlag.Severity.WARNING,
            user=profile.user,
            legal_professional=profile,
            credential=credential,
            detail=disciplinary_notes or Practicing(practicing_status).label,
        )

    from apps.notifications.services import notify_users

    approved = credential.status == S.VERIFIED
    notify_users(
        user_ids=[profile.user_id],
        organization_id=profile.organization_id,
        kind="CREDENTIAL_REVIEWED",
        params={"approved": approved, "credential": credential.jurisdiction_label},
        title="Your licence was confirmed" if approved else "Your licence could not be confirmed",
        body=credential.jurisdiction_label,
        link="/verification",
        resource_type="professional_credential",
        resource_id=credential.id,
    )
    record_audit_event(
        action="professional.credential_verified"
        if approved
        else "professional.credential_rejected",
        resource_type="professional_credential",
        resource_id=credential.id,
        organization_id=profile.organization_id,
        actor_id=reviewer.id if reviewer else None,
        metadata={"outcome": outcome, "practicing_status": practicing_status, "method": method},
    )
    refresh_verification(profile)
    return check


# --- firms (know your business) ----------------------------------------------------------------


def latest_firm_verification(organization) -> FirmVerification | None:
    return organization.firm_verifications.order_by("-submitted_at").first()


def firm_is_verified(organization) -> bool:
    latest = latest_firm_verification(organization)
    return latest is not None and latest.status == FirmVerification.Status.VERIFIED


@transaction.atomic
def submit_firm_verification(
    *,
    organization,
    representative,
    legal_name: str,
    registration_number: str,
    registry_name: str,
    country,
    registered_address: str,
    representative_title: str,
    attested: bool,
    registration_certificate,
    website: str = "",
    proof_of_address=None,
    authority_letter=None,
    ip_address: str | None = None,
) -> FirmVerification:
    if not attested:
        raise ValidationError("Confirm that you are authorised to act for the firm.")
    if organization.firm_verifications.filter(status=FirmVerification.Status.SUBMITTED).exists():
        raise ValidationError("A firm verification is already waiting for review.")
    firm = FirmVerification.objects.create(
        organization=organization,
        legal_name=legal_name.strip(),
        registration_number=registration_number.strip(),
        registry_name=registry_name.strip(),
        country=country,
        registered_address=registered_address.strip(),
        website=website.strip(),
        representative=representative,
        representative_title=representative_title.strip(),
        attested_at=timezone.now(),
        attested_ip=ip_address,
    )
    for upload, kind in (
        (registration_certificate, EvidenceFile.Kind.REGISTRATION_CERTIFICATE),
        (proof_of_address, EvidenceFile.Kind.PROOF_OF_ADDRESS),
        (authority_letter, EvidenceFile.Kind.AUTHORITY_LETTER),
    ):
        if upload is not None:
            evidence.store_evidence(upload=upload, kind=kind, uploaded_by=representative, firm=firm)
    record_audit_event(
        action="verification.firm_submitted",
        resource_type="firm_verification",
        resource_id=firm.id,
        organization_id=organization.id,
        actor_id=representative.id,
    )
    return firm


@transaction.atomic
def review_firm(
    *,
    firm: FirmVerification,
    reviewer,
    approve: bool,
    note: str = "",
    registration_confirmed: bool | None = None,
    address_confirmed: bool | None = None,
    representative_authorized: bool | None = None,
) -> FirmVerification:
    _require_staff(reviewer)
    if firm.status != FirmVerification.Status.SUBMITTED:
        raise ValidationError("Only a filing waiting for review can be decided.")
    for name, value in (
        ("check_registration_confirmed", registration_confirmed),
        ("check_address_confirmed", address_confirmed),
        ("check_representative_authorized", representative_authorized),
    ):
        if value is not None:
            setattr(firm, name, value)
    if approve and not (
        firm.check_registration_confirmed
        and firm.check_address_confirmed
        and firm.check_representative_authorized
    ):
        raise ValidationError(
            "Before approving, confirm the registration, the address and the representative."
        )
    if not approve and not note.strip():
        raise ValidationError("Say why the firm was rejected; the firm will see it.")
    firm.status = FirmVerification.Status.VERIFIED if approve else FirmVerification.Status.REJECTED
    firm.reviewed_by = reviewer
    firm.reviewed_at = timezone.now()
    firm.review_note = note.strip()[:500]
    firm.next_check_due = timezone.localdate() + timedelta(days=365) if approve else None
    firm.save()
    record_audit_event(
        action="verification.firm_approved" if approve else "verification.firm_rejected",
        resource_type="firm_verification",
        resource_id=firm.id,
        organization_id=firm.organization_id,
        actor_id=reviewer.id,
    )
    from apps.notifications.services import notify_users

    notify_users(
        user_ids=[firm.representative_id],
        organization_id=firm.organization_id,
        kind="VERIFICATION_STATUS",
        params={"status": "FIRM_" + firm.status},
        title="Your firm was verified" if approve else "Your firm could not be verified",
        body=firm.legal_name,
        link="/verification",
        resource_type="firm_verification",
        resource_id=firm.id,
    )
    return firm
