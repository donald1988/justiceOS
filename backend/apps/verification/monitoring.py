"""Daily upkeep: licences and IDs expire, registers change, evidence must not be kept forever.

Run by the Celery beat task tasks.run_verification_monitoring, or by hand with
`python manage.py run_verification_monitoring`.
"""

import logging
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from apps.professionals.models import LegalProfessional, ProfessionalCredential

from . import evidence, registry, services
from .models import CredentialCheck, IdentityVerification, VerificationFlag

logger = logging.getLogger(__name__)
Flag = VerificationFlag


def check_licences(today) -> dict:
    counts = {"expired": 0, "rechecked": 0, "due": 0, "overdue": 0}
    verified = ProfessionalCredential.objects.filter(
        status=ProfessionalCredential.Status.VERIFIED
    ).select_related("jurisdiction", "legal_professional__user")
    for credential in verified.iterator():
        profile = credential.legal_professional
        subject = {"user": profile.user, "legal_professional": profile, "credential": credential}
        if credential.expires_at and credential.expires_at < today:
            services.open_flag(
                kind=Flag.Kind.LICENCE_EXPIRED,
                severity=Flag.Severity.WARNING,
                detail=f"Expired on {credential.expires_at.isoformat()}.",
                **subject,
            )
            counts["expired"] += 1
            continue
        if credential.next_check_due is None or credential.next_check_due > today:
            continue
        provider = registry.provider_for(credential.jurisdiction)
        result = None
        if provider is not None:
            try:
                result = provider.lookup(credential)
            except Exception:  # an outage must never approve or reject anybody
                logger.exception("Register lookup failed for credential %s", credential.id)
        if result is not None:
            services.record_credential_check(
                credential=credential,
                reviewer=None,
                method=CredentialCheck.Method.AUTOMATED,
                outcome=result.outcome,
                practicing_status=result.practicing_status,
                name_matches=result.name_matches,
                authority=result.authority,
                source_reference=result.source_reference,
                disciplinary_notes=result.disciplinary_notes,
            )
            counts["rechecked"] += 1
            continue
        deadline = services.recheck_deadline(credential)
        overdue = deadline is not None and today > deadline
        services.open_flag(
            kind=Flag.Kind.RECHECK_OVERDUE if overdue else Flag.Kind.RECHECK_DUE,
            severity=Flag.Severity.WARNING,
            detail=f"Re-check due on {credential.next_check_due.isoformat()}.",
            **subject,
        )
        counts["overdue" if overdue else "due"] += 1
    return counts


def expire_identities(today) -> int:
    expired = IdentityVerification.objects.filter(
        status=IdentityVerification.Status.VERIFIED, document_expires_at__lt=today
    ).select_related("user")
    count = 0
    for identity in expired:
        identity.status = IdentityVerification.Status.EXPIRED
        identity.save(update_fields=["status"])
        services.open_flag(
            kind=Flag.Kind.IDENTITY_EXPIRED,
            severity=Flag.Severity.WARNING,
            user=identity.user,
            detail="The ID used for verification has expired; a new ID check is needed.",
        )
        count += 1
    return count


def purge_identity_evidence(now) -> int:
    """Delete ID images and selfies once the decision is old enough (data minimisation).
    The decision, the checklist and who made it are kept."""
    days = int(getattr(settings, "VERIFICATION_EVIDENCE_RETENTION_DAYS", 90))
    decided = IdentityVerification.objects.filter(
        reviewed_at__lt=now - timedelta(days=days), evidence_purged_at__isnull=True
    ).exclude(status=IdentityVerification.Status.SUBMITTED)
    count = 0
    for identity in decided:
        for file in identity.files.filter(purged_at__isnull=True):
            evidence.purge_evidence(file)
        identity.evidence_purged_at = now
        identity.save(update_fields=["evidence_purged_at"])
        count += 1
    return count


def run_monitoring(now=None) -> dict:
    now = now or timezone.now()
    today = timezone.localdate(now)
    result = check_licences(today)
    result["identities_expired"] = expire_identities(today)
    result["evidence_purged"] = purge_identity_evidence(now)
    changed = 0
    for profile in LegalProfessional.objects.select_related("user").iterator():
        before = profile.verification_status
        if services.refresh_verification(profile).status != before:
            changed += 1
    result["status_changes"] = changed
    return result
