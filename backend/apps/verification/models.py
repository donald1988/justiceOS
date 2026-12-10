"""Proof that a lawyer is who they say they are and may practise where they say they can.

Five layers, each with its own record:

* IdentityVerification: a government ID (and, where the rule asks for it, a selfie), reviewed
  by platform staff or an identity provider.
* CredentialCheck: what the official register or the issuing authority confirmed about a
  licence. An uploaded certificate (EvidenceFile) supports a check but never replaces one.
* FirmVerification: the firm exists, its address is real and the person who filed it may act
  for it.
* VerificationFlag: anything a reviewer must look at: a duplicate licence number, a name that
  changed after the ID check, a licence overdue for its periodic re-check.
* VerificationRule: what each jurisdiction asks for (register, number format, selfie,
  re-check interval). The rule follows the licensing jurisdiction, not where the lawyer lives.

The lawyer's overall status lives on LegalProfessional.verification_status and is only ever
written by services.refresh_verification.
"""

import uuid

from django.conf import settings
from django.db import models

from apps.jurisdictions.models import Country, Jurisdiction
from apps.organizations.models import Organization
from apps.professionals.models import LegalProfessional, ProfessionalCredential


class VerificationRule(models.Model):
    """What one licensing jurisdiction asks for. A jurisdiction without its own rule uses its
    parent's (a US state falls back to "US"), then the default rule (jurisdiction empty)."""

    jurisdiction = models.OneToOneField(
        Jurisdiction,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="verification_rule",
        help_text="Leave empty for the default rule used when nothing more specific exists.",
    )
    registry_name = models.CharField(
        max_length=255, blank=True, help_text="The official register reviewers search."
    )
    registry_url = models.URLField(blank=True)
    identifier_label = models.CharField(
        max_length=64, blank=True, help_text='What the number is called, e.g. "State Bar number".'
    )
    identifier_pattern = models.CharField(
        max_length=128,
        blank=True,
        help_text="Regular expression a well-formed number matches. A mismatch is flagged for "
        "review, never rejected automatically.",
    )
    identifier_example = models.CharField(max_length=64, blank=True)
    requires_selfie = models.BooleanField(
        default=True,
        help_text="Ask for a live selfie with the ID. Turn off where biometric checks are not "
        "lawful or not proportionate.",
    )
    requires_good_standing = models.BooleanField(
        default=False,
        help_text="Ask for a certificate of good standing issued in the last 6 months.",
    )
    recheck_every_days = models.PositiveIntegerField(default=365)
    grace_days = models.PositiveIntegerField(
        default=30, help_text="How long an overdue re-check may wait before services stop."
    )
    notes = models.TextField(blank=True, help_text="Guidance shown to reviewers.")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["jurisdiction__code"]

    def __str__(self) -> str:
        return self.jurisdiction.code if self.jurisdiction is not None else "Default rule"


class IdentityVerification(models.Model):
    """One attempt to prove a person's identity. The newest attempt is the one that counts."""

    class Status(models.TextChoices):
        SUBMITTED = "SUBMITTED", "Waiting for review"
        VERIFIED = "VERIFIED", "Verified"
        REJECTED = "REJECTED", "Rejected"
        EXPIRED = "EXPIRED", "ID document expired"

    class DocumentType(models.TextChoices):
        PASSPORT = "PASSPORT", "Passport"
        NATIONAL_ID = "NATIONAL_ID", "National identity card"
        DRIVERS_LICENSE = "DRIVERS_LICENSE", "Driving licence"
        RESIDENCE_PERMIT = "RESIDENCE_PERMIT", "Residence permit"

    class Method(models.TextChoices):
        DOCUMENT_REVIEW = "DOCUMENT_REVIEW", "Reviewed by JusticeOS staff"
        PROVIDER = "PROVIDER", "Identity-verification provider"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="identity_verifications"
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SUBMITTED)
    method = models.CharField(max_length=24, choices=Method.choices, default=Method.DOCUMENT_REVIEW)
    provider = models.CharField(max_length=64, blank=True)
    provider_reference = models.CharField(max_length=128, blank=True)

    legal_first_name = models.CharField(max_length=150)
    legal_last_name = models.CharField(max_length=150)
    date_of_birth = models.DateField()
    document_type = models.CharField(max_length=24, choices=DocumentType.choices)
    issuing_country = models.ForeignKey(Country, on_delete=models.PROTECT, related_name="+")
    # Only the last characters are kept in clear, for the reviewer; the keyed hash lets us spot
    # one document used by two accounts without storing the number itself.
    document_number_last4 = models.CharField(max_length=4)
    document_number_hash = models.CharField(max_length=64, db_index=True)
    document_expires_at = models.DateField(null=True, blank=True)

    # Reviewer's checklist: approval needs every box that applies to be ticked.
    check_document_authentic = models.BooleanField(
        default=False, help_text="No sign of tampering; security features look right."
    )
    check_name_matches = models.BooleanField(
        default=False, help_text="The name on the ID matches the account and the licence."
    )
    check_selfie_matches = models.BooleanField(
        default=False, help_text="The selfie is the person on the ID (when a selfie is required)."
    )
    selfie_required = models.BooleanField(default=True)

    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    review_note = models.CharField(max_length=500, blank=True)
    # When the ID images were deleted after the decision (data minimisation).
    evidence_purged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-submitted_at"]
        indexes = [models.Index(fields=["status", "submitted_at"])]

    def __str__(self) -> str:
        return f"{self.legal_first_name} {self.legal_last_name} ({self.get_status_display()})"


class FirmVerification(models.Model):
    """Know-your-business check for a law firm. The newest filing is the one that counts."""

    class Status(models.TextChoices):
        SUBMITTED = "SUBMITTED", "Waiting for review"
        VERIFIED = "VERIFIED", "Verified"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="firm_verifications"
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SUBMITTED)
    legal_name = models.CharField(max_length=255)
    registration_number = models.CharField(max_length=128)
    registry_name = models.CharField(
        max_length=255, help_text="Company register, bar firm register or equivalent."
    )
    country = models.ForeignKey(Country, on_delete=models.PROTECT, related_name="+")
    registered_address = models.TextField()
    website = models.URLField(blank=True)
    representative = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    representative_title = models.CharField(
        max_length=128, help_text='Their role, e.g. "Managing partner".'
    )
    attested_at = models.DateTimeField()
    attested_ip = models.GenericIPAddressField(null=True, blank=True)

    check_registration_confirmed = models.BooleanField(
        default=False, help_text="Found in the official register, active, same name and number."
    )
    check_address_confirmed = models.BooleanField(
        default=False, help_text="The address matches the register or a recent proof of address."
    )
    check_representative_authorized = models.BooleanField(
        default=False,
        help_text="The representative is a partner/director or holds a written authority.",
    )

    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    review_note = models.CharField(max_length=500, blank=True)
    next_check_due = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-submitted_at"]
        indexes = [models.Index(fields=["status", "submitted_at"])]

    def __str__(self) -> str:
        return f"{self.legal_name} ({self.get_status_display()})"


class CredentialCheck(models.Model):
    """One look at the official source for a licence. Append-only: corrections are new checks."""

    class Method(models.TextChoices):
        REGISTRY_SEARCH = "REGISTRY_SEARCH", "Searched the official register"
        ISSUER_CONFIRMATION = "ISSUER_CONFIRMATION", "Written confirmation from the issuer"
        AUTOMATED = "AUTOMATED", "Automated register lookup"

    class Outcome(models.TextChoices):
        CONFIRMED = "CONFIRMED", "Confirmed"
        NOT_FOUND = "NOT_FOUND", "Not found in the register"
        MISMATCH = "MISMATCH", "Details do not match"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    credential = models.ForeignKey(
        ProfessionalCredential, on_delete=models.CASCADE, related_name="checks"
    )
    method = models.CharField(max_length=24, choices=Method.choices)
    outcome = models.CharField(max_length=16, choices=Outcome.choices)
    practicing_status = models.CharField(
        max_length=16, choices=ProfessionalCredential.PracticingStatus.choices
    )
    name_matches = models.BooleanField(
        default=False, help_text="The register shows the same name as the verified ID."
    )
    authority = models.CharField(
        max_length=255, help_text="Who answered, e.g. the State Bar of Texas."
    )
    disciplinary_notes = models.TextField(
        blank=True, help_text="Restrictions, conditions or sanctions shown by the register."
    )
    source_reference = models.CharField(
        max_length=500, help_text="Register URL searched, or the issuer's letter reference."
    )
    checked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    checked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-checked_at"]

    def __str__(self) -> str:
        return f"{self.get_outcome_display()} / {self.get_practicing_status_display()}"


class EvidenceFile(models.Model):
    """A file sent in support of a verification. Stored encrypted; only staff can open it."""

    class Kind(models.TextChoices):
        ID_FRONT = "ID_FRONT", "ID document (front)"
        ID_BACK = "ID_BACK", "ID document (back)"
        SELFIE = "SELFIE", "Selfie"
        ADMISSION_CERTIFICATE = "ADMISSION_CERTIFICATE", "Admission or licence certificate"
        GOOD_STANDING = "GOOD_STANDING", "Certificate of good standing"
        PRACTICE_CERTIFICATE = "PRACTICE_CERTIFICATE", "Current practising certificate"
        REGISTRATION_CERTIFICATE = "REGISTRATION_CERTIFICATE", "Firm registration certificate"
        PROOF_OF_ADDRESS = "PROOF_OF_ADDRESS", "Proof of office address"
        AUTHORITY_LETTER = "AUTHORITY_LETTER", "Authority to act for the firm"
        OTHER = "OTHER", "Other supporting document"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=32, choices=Kind.choices)
    identity = models.ForeignKey(
        IdentityVerification, on_delete=models.CASCADE, null=True, blank=True, related_name="files"
    )
    credential = models.ForeignKey(
        ProfessionalCredential,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="evidence_files",
    )
    firm = models.ForeignKey(
        FirmVerification, on_delete=models.CASCADE, null=True, blank=True, related_name="files"
    )
    storage_key = models.CharField(max_length=512, blank=True)
    filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=128)
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    purged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                name="evidence_file_has_one_subject",
                condition=(
                    models.Q(identity__isnull=False, credential__isnull=True, firm__isnull=True)
                    | models.Q(identity__isnull=True, credential__isnull=False, firm__isnull=True)
                    | models.Q(identity__isnull=True, credential__isnull=True, firm__isnull=False)
                ),
            )
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()}: {self.filename}"


class VerificationFlag(models.Model):
    """Something a reviewer has to look at. A BLOCKING flag stops professional services until
    it is resolved; a WARNING only shows in the review queue and to the lawyer."""

    class Kind(models.TextChoices):
        DUPLICATE_LICENCE = "DUPLICATE_LICENCE", "Licence number claimed by another account"
        DUPLICATE_IDENTITY = "DUPLICATE_IDENTITY", "ID document used by another account"
        IDENTIFIER_FORMAT = "IDENTIFIER_FORMAT", "Licence number has an unusual format"
        NAME_CHANGED = "NAME_CHANGED", "Name changed after the ID check"
        RECHECK_DUE = "RECHECK_DUE", "Periodic licence re-check is due"
        RECHECK_OVERDUE = "RECHECK_OVERDUE", "Periodic licence re-check is overdue"
        LICENCE_EXPIRED = "LICENCE_EXPIRED", "Licence expired"
        IDENTITY_EXPIRED = "IDENTITY_EXPIRED", "ID document expired"
        REGISTRY_RESTRICTION = "REGISTRY_RESTRICTION", "Register shows a restriction"
        LEGACY_PROFILE = "LEGACY_PROFILE", "Verified before identity checks existed"

    class Severity(models.TextChoices):
        WARNING = "WARNING", "Warning"
        BLOCKING = "BLOCKING", "Blocking"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=32, choices=Kind.choices)
    severity = models.CharField(max_length=16, choices=Severity.choices)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="verification_flags"
    )
    legal_professional = models.ForeignKey(
        LegalProfessional,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="verification_flags",
    )
    credential = models.ForeignKey(
        ProfessionalCredential,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="verification_flags",
    )
    detail = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    resolution_note = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "resolved_at"])]

    def __str__(self) -> str:
        return self.get_kind_display()

    @property
    def is_open(self) -> bool:
        return self.resolved_at is None
