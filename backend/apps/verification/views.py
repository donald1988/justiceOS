"""Verification API.

Lawyers (/api/v1/verification/me/...): see where they stand, send their ID, add licence
documents, and, for firm administrators, file the firm's verification.

Staff (/api/v1/verification/staff/...): the review dashboard. Verification reviewers and
platform administrators only;
every opening of an evidence file is audited.
"""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.audit.services import record_audit_event
from apps.jurisdictions.models import Country, Jurisdiction
from apps.organizations.models import OrganizationMembership
from apps.organizations.policies import has_permission
from apps.professionals.models import LegalProfessional, ProfessionalCredential
from apps.professionals.selectors import get_own_profile

from . import evidence, rules, services
from .models import (
    CredentialCheck,
    EvidenceFile,
    FirmVerification,
    IdentityVerification,
    VerificationFlag,
)

FIRM_PERMISSION = "organization.manage"


class UploadThrottle(UserRateThrottle):
    """ID and document uploads are heavy and sensitive: a handful an hour is plenty."""

    rate = "20/hour"
    scope = "verification_upload"


def _membership(request) -> OrganizationMembership | None:
    scope = getattr(request, "tenant_scope", None)
    if scope is None:
        return None
    return (
        OrganizationMembership.objects.select_related("organization")
        .filter(id=scope.membership_id, user=request.user, is_active=True)
        .first()
    )


def _name(user) -> str:
    return f"{user.first_name} {user.last_name}".strip() or user.email


def _client_ip(request) -> str | None:
    return request.META.get("REMOTE_ADDR") or None


def _run(action, ok_status=status.HTTP_200_OK):
    try:
        return Response(action(), status=ok_status)
    except PermissionError as error:
        return Response({"detail": str(error)}, status=status.HTTP_403_FORBIDDEN)
    except ValidationError as error:
        return Response({"detail": " ".join(error.messages)}, status=status.HTTP_400_BAD_REQUEST)


# --- shapes shared by the lawyer and staff views ------------------------------------------------


def _rule_row(rule) -> dict | None:
    if rule is None:
        return None
    return {
        "jurisdiction_code": rule.jurisdiction.code if rule.jurisdiction_id else None,
        "registry_name": rule.registry_name,
        "registry_url": rule.registry_url,
        "identifier_label": rule.identifier_label,
        "identifier_example": rule.identifier_example,
        "requires_selfie": rule.requires_selfie,
        "requires_good_standing": rule.requires_good_standing,
        "recheck_every_days": rule.recheck_every_days,
        "notes": rule.notes,
    }


def _file_row(file: EvidenceFile) -> dict:
    return {
        "id": str(file.id),
        "kind": file.kind,
        "filename": file.filename,
        "content_type": file.content_type,
        "size": file.size,
        "created_at": file.created_at,
        "purged": file.purged_at is not None,
    }


def _check_row(check: CredentialCheck) -> dict:
    reviewer = check.checked_by
    return {
        "id": str(check.id),
        "method": check.method,
        "outcome": check.outcome,
        "practicing_status": check.practicing_status,
        "name_matches": check.name_matches,
        "authority": check.authority,
        "source_reference": check.source_reference,
        "disciplinary_notes": check.disciplinary_notes,
        "checked_by": _name(reviewer) if reviewer else "Automated",
        "checked_at": check.checked_at,
    }


def _licence_row(credential: ProfessionalCredential, *, staff: bool = False) -> dict:
    row = {
        "id": str(credential.id),
        "credential_type": credential.credential_type,
        "jurisdiction_code": credential.jurisdiction.code if credential.jurisdiction_id else None,
        "jurisdiction_label": credential.jurisdiction_label,
        "issuing_authority": credential.issuing_authority,
        "identifier": credential.identifier,
        "expires_at": credential.expires_at,
        "status": credential.status,
        "practicing_status": credential.practicing_status,
        "last_checked_at": credential.last_checked_at,
        "next_check_due": credential.next_check_due,
        "review_note": credential.review_note,
        "rule": _rule_row(rules.rule_for(credential.jurisdiction)),
        "files": [_file_row(f) for f in credential.evidence_files.all()],
    }
    checks = list(credential.checks.select_related("checked_by"))
    row["checks"] = [_check_row(c) for c in (checks if staff else checks[:1])]
    if not staff:
        # The lawyer sees who confirmed it and when, not the reviewer's identity or notes.
        for check in row["checks"]:
            check.pop("checked_by")
            check.pop("disciplinary_notes")
    return row


def _identity_row(identity: IdentityVerification | None, *, staff: bool = False) -> dict | None:
    if identity is None:
        return None
    row = {
        "id": str(identity.id),
        "status": identity.status,
        "document_type": identity.document_type,
        "issuing_country": identity.issuing_country_id,
        "document_expires_at": identity.document_expires_at,
        "submitted_at": identity.submitted_at,
        "reviewed_at": identity.reviewed_at,
        "review_note": identity.review_note,
        "selfie_required": identity.selfie_required,
    }
    if staff:
        row.update(
            legal_first_name=identity.legal_first_name,
            legal_last_name=identity.legal_last_name,
            date_of_birth=identity.date_of_birth,
            document_number_last4=identity.document_number_last4,
            check_document_authentic=identity.check_document_authentic,
            check_name_matches=identity.check_name_matches,
            check_selfie_matches=identity.check_selfie_matches,
            evidence_purged_at=identity.evidence_purged_at,
            files=[_file_row(f) for f in identity.files.all()],
        )
    return row


def _flag_row(flag: VerificationFlag, *, staff: bool = False) -> dict:
    row = {
        "id": str(flag.id),
        "kind": flag.kind,
        "severity": flag.severity,
        "credential_id": str(flag.credential_id) if flag.credential_id else None,
        "created_at": flag.created_at,
        "resolved_at": flag.resolved_at,
    }
    if staff:
        row.update(detail=flag.detail, resolution_note=flag.resolution_note)
    return row


def _firm_row(firm: FirmVerification | None, *, staff: bool = False) -> dict | None:
    if firm is None:
        return None
    row = {
        "id": str(firm.id),
        "organization_id": str(firm.organization_id),
        "organization_name": firm.organization.name,
        "status": firm.status,
        "legal_name": firm.legal_name,
        "registration_number": firm.registration_number,
        "registry_name": firm.registry_name,
        "country": firm.country_id,
        "registered_address": firm.registered_address,
        "website": firm.website,
        "representative_name": _name(firm.representative),
        "representative_title": firm.representative_title,
        "submitted_at": firm.submitted_at,
        "reviewed_at": firm.reviewed_at,
        "review_note": firm.review_note,
        "next_check_due": firm.next_check_due,
        "files": [_file_row(f) for f in firm.files.all()],
    }
    if staff:
        row.update(
            representative_email=firm.representative.email,
            attested_at=firm.attested_at,
            attested_ip=firm.attested_ip,
            check_registration_confirmed=firm.check_registration_confirmed,
            check_address_confirmed=firm.check_address_confirmed,
            check_representative_authorized=firm.check_representative_authorized,
        )
    return row


def _assessment_row(profile: LegalProfessional) -> dict:
    result = services.assess(profile)
    return {
        "status": profile.verification_status,
        "computed_status": result.status,
        "verified_since": profile.verified_since,
        "grace_until": profile.verification_grace_until,
        "steps": [
            {"key": s.key, "state": s.state, "reason": s.reason, "due": s.due} for s in result.steps
        ],
        "mfa_required": services.mfa_required(),
    }


def _dossier(profile: LegalProfessional, *, staff: bool) -> dict:
    user = profile.user
    flags = VerificationFlag.objects.filter(user=user).filter(
        legal_professional__isnull=True
    ) | VerificationFlag.objects.filter(legal_professional=profile)
    if not staff:
        flags = flags.filter(resolved_at__isnull=True)
    credentials = profile.credentials.select_related("jurisdiction").prefetch_related(
        "evidence_files"
    )
    return {
        "profile_id": str(profile.id),
        "name": _name(user),
        "email": user.email if staff else None,
        "organization": {"id": str(profile.organization_id), "name": profile.organization.name},
        **_assessment_row(profile),
        "identity": _identity_row(services.latest_identity(user), staff=staff),
        "selfie_required": services.selfie_required_for(user),
        "licences": [_licence_row(c, staff=staff) for c in credentials],
        "flags": [_flag_row(f, staff=staff) for f in flags.order_by("-created_at")[:50]],
    }


# --- lawyer endpoints ---------------------------------------------------------------------------


class MyVerificationView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _membership(request)
        if membership is None:
            return Response({"detail": "Choose a workspace first."}, status=404)
        profile = get_own_profile(organization=membership.organization, user=request.user)
        if profile is not None:
            # Cheap, and means the page never shows a status the daily job has not caught up on.
            services.refresh_verification(profile)
            profile.refresh_from_db()
        can_manage_firm = has_permission(membership=membership, permission_code=FIRM_PERMISSION)
        firm = services.latest_firm_verification(membership.organization)
        payload = {
            "profile": _dossier(profile, staff=False) if profile is not None else None,
            "firm": {
                "can_manage": can_manage_firm,
                "is_firm": membership.organization.organization_type != "INDIVIDUAL",
                "latest": _firm_row(firm) if can_manage_firm else None,
                "status": firm.status if firm else None,
            },
        }
        return Response(payload)


class IdentitySubmitSerializer(serializers.Serializer):
    legal_first_name = serializers.CharField(max_length=150)
    legal_last_name = serializers.CharField(max_length=150)
    date_of_birth = serializers.DateField()
    document_type = serializers.ChoiceField(choices=IdentityVerification.DocumentType.choices)
    issuing_country = serializers.SlugRelatedField(
        slug_field="code", queryset=Country.objects.all()
    )
    document_number = serializers.CharField(max_length=64)
    document_expires_at = serializers.DateField(required=False, allow_null=True)
    front = serializers.FileField()
    back = serializers.FileField(required=False, allow_null=True)
    selfie = serializers.FileField(required=False, allow_null=True)


class MyIdentityView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [UploadThrottle]

    def post(self, request):
        serializer = IdentitySubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return _run(
            lambda: _identity_row(
                services.submit_identity(user=request.user, ip_address=_client_ip(request), **data)
            ),
            status.HTTP_201_CREATED,
        )


class MyCredentialEvidenceView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [UploadThrottle]

    def post(self, request, credential_id):
        membership = _membership(request)
        credential = get_object_or_404(
            ProfessionalCredential,
            id=credential_id,
            legal_professional__user=request.user,
            legal_professional__organization_id=getattr(membership, "organization_id", None),
        )
        upload = request.FILES.get("file")
        if upload is None:
            return Response({"detail": "Choose a file."}, status=400)
        return _run(
            lambda: _file_row(
                services.add_credential_evidence(
                    credential=credential,
                    upload=upload,
                    kind=request.data.get("kind", ""),
                    uploaded_by=request.user,
                )
            ),
            status.HTTP_201_CREATED,
        )


class FirmSubmitSerializer(serializers.Serializer):
    legal_name = serializers.CharField(max_length=255)
    registration_number = serializers.CharField(max_length=128)
    registry_name = serializers.CharField(max_length=255)
    country = serializers.SlugRelatedField(slug_field="code", queryset=Country.objects.all())
    registered_address = serializers.CharField(max_length=2000)
    website = serializers.URLField(required=False, allow_blank=True)
    representative_title = serializers.CharField(max_length=128)
    attested = serializers.BooleanField()
    registration_certificate = serializers.FileField()
    proof_of_address = serializers.FileField(required=False, allow_null=True)
    authority_letter = serializers.FileField(required=False, allow_null=True)


class FirmVerificationView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [UploadThrottle]

    def post(self, request):
        membership = _membership(request)
        if membership is None or not has_permission(
            membership=membership, permission_code=FIRM_PERMISSION
        ):
            return Response({"detail": "Only a firm administrator can do this."}, status=403)
        serializer = FirmSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return _run(
            lambda: _firm_row(
                services.submit_firm_verification(
                    organization=membership.organization,
                    representative=request.user,
                    ip_address=_client_ip(request),
                    **serializer.validated_data,
                )
            ),
            status.HTTP_201_CREATED,
        )


class RuleView(APIView):
    """What a licensing jurisdiction's register looks like, for the licence form's hints."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, code):
        jurisdiction = get_object_or_404(Jurisdiction, code=code)
        return Response(_rule_row(rules.rule_for(jurisdiction)))


# --- staff review dashboard ---------------------------------------------------------------------


class IsVerificationStaff(permissions.BasePermission):
    def has_permission(self, request, view):
        from apps.staff.roles import can_review_verifications

        return can_review_verifications(request.user)


class StaffQueueView(APIView):
    permission_classes = [IsVerificationStaff]

    def get(self, request):
        today = timezone.localdate()
        Status = LegalProfessional.VerificationStatus
        identities = IdentityVerification.objects.filter(
            status=IdentityVerification.Status.SUBMITTED
        ).select_related("user")
        pending_licences = ProfessionalCredential.objects.filter(
            status=ProfessionalCredential.Status.PENDING
        ).select_related("legal_professional__user", "legal_professional__organization")
        due_licences = ProfessionalCredential.objects.filter(
            status=ProfessionalCredential.Status.VERIFIED,
            next_check_due__lte=today + timedelta(days=30),
        ).select_related("legal_professional__user", "legal_professional__organization")
        firms = FirmVerification.objects.filter(
            status=FirmVerification.Status.SUBMITTED
        ).select_related("organization", "representative")
        flags = VerificationFlag.objects.filter(resolved_at__isnull=True).select_related("user")

        def person(user) -> dict:
            return {"user_id": str(user.id), "name": _name(user)}

        def profile_ids(user_id) -> list[str]:
            return [
                str(pk)
                for pk in LegalProfessional.objects.filter(user_id=user_id).values_list(
                    "id", flat=True
                )
            ]

        def licence_item(credential) -> dict:
            profile = credential.legal_professional
            return {
                "credential_id": str(credential.id),
                "profile_id": str(profile.id),
                **person(profile.user),
                "organization": profile.organization.name,
                "jurisdiction_label": credential.jurisdiction_label,
                "identifier": credential.identifier,
                "next_check_due": credential.next_check_due,
                "created_at": credential.created_at,
            }

        return Response(
            {
                "counts": {
                    status_value: LegalProfessional.objects.filter(
                        verification_status=status_value
                    ).count()
                    for status_value in Status.values
                },
                "identities": [
                    {
                        "identity_id": str(i.id),
                        **person(i.user),
                        "profile_ids": profile_ids(i.user_id),
                        "submitted_at": i.submitted_at,
                    }
                    for i in identities[:100]
                ],
                "licences": [licence_item(c) for c in pending_licences[:100]],
                "rechecks": [
                    licence_item(c) for c in due_licences.order_by("next_check_due")[:100]
                ],
                "firms": [_firm_row(f, staff=True) for f in firms[:100]],
                "flags": [
                    {
                        **_flag_row(f, staff=True),
                        **person(f.user),
                        "profile_ids": (
                            [str(f.legal_professional_id)]
                            if f.legal_professional_id
                            else profile_ids(f.user_id)
                        ),
                    }
                    for f in flags[:100]
                ],
            }
        )


class StaffDossierView(APIView):
    permission_classes = [IsVerificationStaff]

    def get(self, request, profile_id):
        profile = get_object_or_404(
            LegalProfessional.objects.select_related("user", "organization"), id=profile_id
        )
        record_audit_event(
            action="verification.dossier_viewed",
            resource_type="legal_professional",
            resource_id=profile.id,
            actor_id=request.user.id,
            sensitivity="RESTRICTED",
        )
        dossier = _dossier(profile, staff=True)
        dossier["firm"] = _firm_row(
            services.latest_firm_verification(profile.organization), staff=True
        )
        return Response(dossier)


class IdentityReviewSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    document_authentic = serializers.BooleanField(required=False, allow_null=True, default=None)
    name_matches = serializers.BooleanField(required=False, allow_null=True, default=None)
    selfie_matches = serializers.BooleanField(required=False, allow_null=True, default=None)


class StaffIdentityReviewView(APIView):
    permission_classes = [IsVerificationStaff]
    parser_classes = [JSONParser]

    def post(self, request, identity_id):
        identity = get_object_or_404(IdentityVerification, id=identity_id)
        serializer = IdentityReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return _run(
            lambda: _identity_row(
                services.review_identity(
                    identity=identity, reviewer=request.user, **serializer.validated_data
                ),
                staff=True,
            )
        )


class CredentialCheckSerializer(serializers.Serializer):
    method = serializers.ChoiceField(
        choices=[
            CredentialCheck.Method.REGISTRY_SEARCH,
            CredentialCheck.Method.ISSUER_CONFIRMATION,
        ]
    )
    outcome = serializers.ChoiceField(choices=CredentialCheck.Outcome.choices)
    practicing_status = serializers.ChoiceField(
        choices=ProfessionalCredential.PracticingStatus.choices
    )
    name_matches = serializers.BooleanField()
    authority = serializers.CharField(max_length=255)
    source_reference = serializers.CharField(max_length=500)
    disciplinary_notes = serializers.CharField(required=False, allow_blank=True, default="")


class StaffCredentialCheckView(APIView):
    permission_classes = [IsVerificationStaff]
    parser_classes = [JSONParser]

    def post(self, request, credential_id):
        credential = get_object_or_404(
            ProfessionalCredential.objects.select_related("legal_professional__user"),
            id=credential_id,
        )
        serializer = CredentialCheckSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return _run(
            lambda: _check_row(
                services.record_credential_check(
                    credential=credential, reviewer=request.user, **serializer.validated_data
                )
            )
        )


class FirmReviewSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    registration_confirmed = serializers.BooleanField(required=False, allow_null=True, default=None)
    address_confirmed = serializers.BooleanField(required=False, allow_null=True, default=None)
    representative_authorized = serializers.BooleanField(
        required=False, allow_null=True, default=None
    )


class StaffFirmReviewView(APIView):
    permission_classes = [IsVerificationStaff]
    parser_classes = [JSONParser]

    def post(self, request, firm_id):
        firm = get_object_or_404(
            FirmVerification.objects.select_related("organization", "representative"), id=firm_id
        )
        serializer = FirmReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return _run(
            lambda: _firm_row(
                services.review_firm(firm=firm, reviewer=request.user, **serializer.validated_data),
                staff=True,
            )
        )


class StaffFlagResolveView(APIView):
    permission_classes = [IsVerificationStaff]
    parser_classes = [JSONParser]

    def post(self, request, flag_id):
        flag = get_object_or_404(VerificationFlag, id=flag_id)
        note = str(request.data.get("note", ""))
        return _run(
            lambda: _flag_row(
                services.resolve_flag(flag=flag, reviewer=request.user, note=note), staff=True
            )
        )


class StaffEvidenceView(APIView):
    """Streams one decrypted evidence file to staff. Never cached, never sniffed, audited."""

    permission_classes = [IsVerificationStaff]

    def get(self, request, file_id):
        file = get_object_or_404(EvidenceFile, id=file_id)
        try:
            content = evidence.read_evidence(file)
        except FileNotFoundError as error:
            return Response({"detail": str(error)}, status=status.HTTP_410_GONE)
        record_audit_event(
            action="verification.evidence_opened",
            resource_type="evidence_file",
            resource_id=file.id,
            actor_id=request.user.id,
            sensitivity="RESTRICTED",
            metadata={"kind": file.kind},
        )
        response = HttpResponse(content, content_type=file.content_type)
        response["Content-Disposition"] = f'inline; filename="evidence-{file.id}"'
        response["Cache-Control"] = "no-store"
        response["X-Content-Type-Options"] = "nosniff"
        # Images open in a locked-down sandbox; a PDF needs the browser's viewer, which a
        # sandboxed response would block.
        sandbox = "" if file.content_type == "application/pdf" else "; sandbox"
        response["Content-Security-Policy"] = f"default-src 'none'; img-src 'self'{sandbox}"
        return response
