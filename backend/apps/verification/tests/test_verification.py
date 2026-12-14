from datetime import date, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import MFAConfiguration
from apps.audit.models import AuditEvent
from apps.documents.storage import get_storage_provider
from apps.jurisdictions.models import Country, Jurisdiction
from apps.organizations.models import Role
from apps.organizations.services import create_firm_member
from apps.professionals.models import LegalProfessional, ProfessionalCredential
from apps.professionals.services import create_directory_inquiry, submit_credential
from apps.professionals.tests.test_directory_trust_and_inquiries import (
    _firm_client,
    _listed_professional,
    _user,
)
from apps.staff.services import set_roles
from apps.verification import evidence, monitoring, registry, rules, services
from apps.verification.models import (
    CredentialCheck,
    EvidenceFile,
    FirmVerification,
    IdentityVerification,
    VerificationFlag,
)
from apps.verification.testing import (
    complete_identity_and_security,
    confirm_licence,
    verification_reviewer,
    verify_lawyer,
)

Status = LegalProfessional.VerificationStatus
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200


def _jpeg(name="photo.jpg"):
    return SimpleUploadedFile(name, JPEG, content_type="image/jpeg")


def _unverified(email="new@firm.test", firm="New Law"):
    owner, result, profile = _listed_professional(email, firm, verified=False)
    return owner, result, profile


def _status(profile) -> str:
    profile.refresh_from_db()
    return profile.verification_status


def _identity_payload(**overrides):
    payload = {
        "legal_first_name": "Ada",
        "legal_last_name": "Lovelace",
        "date_of_birth": "1985-04-02",
        "document_type": "PASSPORT",
        "issuing_country": "US",
        "document_number": "P1234567",
        "document_expires_at": (date.today() + timedelta(days=900)).isoformat(),
        "front": _jpeg("front.jpg"),
        "selfie": _jpeg("selfie.jpg"),
    }
    payload.update(overrides)
    return payload


def _texas_licence(profile, identifier="24012345"):
    return submit_credential(
        legal_professional=profile,
        submitted_by=profile.user,
        jurisdiction=Jurisdiction.objects.get(code="US-TX"),
        jurisdiction_label="Texas",
        identifier=identifier,
    )


# --- the decision ----------------------------------------------------------------------------


@pytest.mark.django_db
def test_a_licence_alone_does_not_make_a_verified_lawyer() -> None:
    _owner, _result, profile = _unverified()
    assert _status(profile) == Status.PENDING

    credential = _texas_licence(profile)
    assert _status(profile) == Status.UNDER_REVIEW  # licence waiting for review

    confirm_licence(credential)
    assert _status(profile) == Status.PENDING  # still no ID, email or MFA

    complete_identity_and_security(profile.user)
    services.refresh_verification(profile)
    assert _status(profile) == Status.VERIFIED
    assert profile.verified_since is not None


@pytest.mark.django_db
def test_every_step_is_required(settings) -> None:
    settings.VERIFICATION_REQUIRE_MFA = True
    _owner, _result, profile = _listed_professional("a@firm.test", "A Law")
    assert _status(profile) == Status.VERIFIED

    MFAConfiguration.objects.filter(user=profile.user).delete()  # signal re-checks
    assert _status(profile) == Status.SUSPENDED
    steps = {s.key: s.state for s in services.assess(profile).steps}
    assert steps["mfa"] == "action"

    MFAConfiguration.objects.create(user=profile.user, encrypted_totp_secret="x", is_confirmed=True)
    assert _status(profile) == Status.VERIFIED


@pytest.mark.django_db
def test_unverified_lawyers_cannot_take_requests_bookings_or_clients() -> None:
    _owner, _result, profile = _unverified()
    prospect = _user("pat@client.test", is_email_verified=True)

    with pytest.raises(ValidationError, match="receive consultation requests"):
        create_directory_inquiry(
            legal_professional=profile, requested_by=prospect, name="Pat", message="Help"
        )
    from apps.scheduling.services import book_consultation

    with pytest.raises(ValidationError, match="accept bookings"):
        book_consultation(
            professional=profile,
            requested_by=prospect,
            start_at=timezone.now() + timedelta(days=2),
            location_type="VIDEO",
            name="Pat",
        )


# --- identity ----------------------------------------------------------------------------------


@pytest.mark.django_db
def test_lawyer_sends_an_id_which_is_stored_encrypted_and_reviewed_by_staff() -> None:
    owner, result, profile = _unverified()
    api = _firm_client(owner, result.organization)

    response = api.post(reverse("verification-identity"), _identity_payload(), format="multipart")

    assert response.status_code == 201, response.data
    identity = IdentityVerification.objects.get(user=owner)
    assert identity.document_number_last4 == "4567"
    assert "P1234567" not in str(IdentityVerification.objects.filter(pk=identity.pk).values())
    front = identity.files.get(kind=EvidenceFile.Kind.ID_FRONT)
    with get_storage_provider().open(key=front.storage_key) as handle:
        assert handle.read() != JPEG  # encrypted at rest
    assert evidence.read_evidence(front) == JPEG

    # The lawyer sees the status, never the reviewer's fields or other people's data.
    mine = api.get(reverse("verification-me")).data["profile"]
    assert mine["identity"]["status"] == "SUBMITTED"
    assert "legal_first_name" not in mine["identity"]

    staff = verification_reviewer()
    with pytest.raises(ValidationError, match="confirm"):
        services.review_identity(identity=identity, reviewer=staff, approve=True)
    services.review_identity(
        identity=identity,
        reviewer=staff,
        approve=True,
        document_authentic=True,
        name_matches=True,
        selfie_matches=True,
    )
    identity.refresh_from_db()
    assert identity.status == IdentityVerification.Status.VERIFIED


@pytest.mark.django_db
def test_id_upload_rules() -> None:
    owner, result, _profile = _unverified()
    api = _firm_client(owner, result.organization)
    url = reverse("verification-identity")

    no_selfie = api.post(url, _identity_payload(selfie=""), format="multipart")
    expired = api.post(url, _identity_payload(document_expires_at="2020-01-01"), format="multipart")
    not_an_image = api.post(
        url,
        _identity_payload(front=SimpleUploadedFile("x.jpg", b"MZ\x90\x00 not an image")),
        format="multipart",
    )

    assert no_selfie.status_code == 400 and "selfie" in no_selfie.data["detail"]
    assert expired.status_code == 400
    assert not_an_image.status_code == 400
    assert not IdentityVerification.objects.exists()


@pytest.mark.django_db
def test_selfie_not_asked_where_the_licensing_rule_turns_it_off() -> None:
    _owner, _result, profile = _unverified()
    submit_credential(
        legal_professional=profile,
        submitted_by=profile.user,
        jurisdiction=Jurisdiction.objects.get(code="FR"),
        jurisdiction_label="France",
        identifier="Paris",
    )
    assert services.selfie_required_for(profile.user) is False


@pytest.mark.django_db
def test_the_same_id_on_two_accounts_is_blocked_for_review() -> None:
    first_owner, first_result, _p = _unverified("one@firm.test", "One Law")
    second_owner, second_result, second = _unverified("two@firm.test", "Two Law")
    for owner, result in ((first_owner, first_result), (second_owner, second_result)):
        api = _firm_client(owner, result.organization)
        assert (
            api.post(
                reverse("verification-identity"), _identity_payload(), format="multipart"
            ).status_code
            == 201
        )

    flag = VerificationFlag.objects.get(kind=VerificationFlag.Kind.DUPLICATE_IDENTITY)
    assert flag.user == second_owner and flag.severity == VerificationFlag.Severity.BLOCKING


@pytest.mark.django_db
def test_a_name_change_after_the_id_check_suspends_until_a_new_id_is_approved() -> None:
    _owner, _result, profile = _listed_professional("a@firm.test", "A Law")
    user = profile.user

    user.last_name = "Someone-Else"
    user.save()

    assert _status(profile) == Status.SUSPENDED
    flag = VerificationFlag.objects.get(kind=VerificationFlag.Kind.NAME_CHANGED)
    services.resolve_flag(flag=flag, reviewer=verification_reviewer(), note="Marriage certificate")
    assert _status(profile) == Status.VERIFIED


@pytest.mark.django_db
def test_staff_cannot_review_themselves() -> None:
    staff = _user("staff@justiceos.test", is_staff=True)
    set_roles(staff, {"verification_reviewer"})
    identity = IdentityVerification.objects.create(
        user=staff,
        legal_first_name="S",
        legal_last_name="T",
        date_of_birth=date(1980, 1, 1),
        document_type="PASSPORT",
        issuing_country=Country.objects.get(code="US"),
        document_number_last4="1234",
        document_number_hash="x",
    )
    with pytest.raises(PermissionError):
        services.review_identity(identity=identity, reviewer=staff, approve=False, note="no")


# --- licences ----------------------------------------------------------------------------------


@pytest.mark.django_db
def test_rules_follow_the_licensing_jurisdiction_and_flag_odd_numbers() -> None:
    texas = rules.rule_for(Jurisdiction.objects.get(code="US-TX"))
    utah = rules.rule_for(Jurisdiction.objects.get(code="US-UT"))
    assert texas.registry_name == "State Bar of Texas"
    assert utah.jurisdiction.code == "US"  # falls back to the country rule

    _owner, _result, profile = _unverified()
    _texas_licence(profile, identifier="ABC")
    flag = VerificationFlag.objects.get(kind=VerificationFlag.Kind.IDENTIFIER_FORMAT)
    assert flag.severity == VerificationFlag.Severity.WARNING
    assert "24012345" in flag.detail


@pytest.mark.django_db
def test_a_licence_number_claimed_twice_blocks_the_second_claim() -> None:
    _o1, _r1, first = _unverified("one@firm.test", "One Law")
    _o2, _r2, second = _unverified("two@firm.test", "Two Law")
    _texas_licence(first, "24012345")
    _texas_licence(second, "24 012 345")

    flag = VerificationFlag.objects.get(kind=VerificationFlag.Kind.DUPLICATE_LICENCE)
    assert flag.user == second.user
    complete_identity_and_security(second.user)
    confirm_licence(second.credentials.get())
    assert _status(second) == Status.UNDER_REVIEW  # blocked until a reviewer settles it


@pytest.mark.django_db
def test_approval_needs_a_named_source_and_a_suspended_register_entry_stops_services() -> None:
    _owner, _result, profile = _listed_professional("a@firm.test", "A Law")
    credential = profile.credentials.get()
    staff = verification_reviewer()

    with pytest.raises(ValidationError, match="who confirmed"):
        services.record_credential_check(
            credential=credential,
            reviewer=staff,
            method=CredentialCheck.Method.REGISTRY_SEARCH,
            outcome=CredentialCheck.Outcome.CONFIRMED,
            practicing_status="ACTIVE",
            name_matches=True,
            authority="",
            source_reference="",
        )
    services.record_credential_check(
        credential=credential,
        reviewer=staff,
        method=CredentialCheck.Method.REGISTRY_SEARCH,
        outcome=CredentialCheck.Outcome.CONFIRMED,
        practicing_status="SUSPENDED",
        name_matches=True,
        authority="State Bar of New York",
        source_reference="https://example.org/register/123",
        disciplinary_notes="Suspended for 6 months.",
    )

    credential.refresh_from_db()
    assert credential.status == ProfessionalCredential.Status.SUSPENDED
    assert _status(profile) == Status.SUSPENDED
    assert VerificationFlag.objects.filter(kind=VerificationFlag.Kind.REGISTRY_RESTRICTION).exists()


@pytest.mark.django_db
def test_a_rejected_licence_with_nothing_else_pending_rejects_the_lawyer() -> None:
    _owner, _result, profile = _unverified()
    credential = _texas_licence(profile)
    complete_identity_and_security(profile.user)
    services.record_credential_check(
        credential=credential,
        reviewer=verification_reviewer(),
        method=CredentialCheck.Method.REGISTRY_SEARCH,
        outcome=CredentialCheck.Outcome.NOT_FOUND,
        practicing_status="UNKNOWN",
        name_matches=False,
        authority="State Bar of Texas",
        source_reference="https://www.texasbar.com/",
    )
    assert _status(profile) == Status.REJECTED


# --- monitoring --------------------------------------------------------------------------------


@pytest.mark.django_db
def test_an_overdue_recheck_suspends_after_the_grace_period() -> None:
    _owner, _result, profile = _listed_professional("a@firm.test", "A Law")
    credential = profile.credentials.get()
    today = timezone.localdate()

    ProfessionalCredential.objects.filter(pk=credential.pk).update(next_check_due=today)
    monitoring.run_monitoring()
    assert _status(profile) == Status.VERIFIED
    assert VerificationFlag.objects.filter(kind=VerificationFlag.Kind.RECHECK_DUE).exists()

    ProfessionalCredential.objects.filter(pk=credential.pk).update(
        next_check_due=today - timedelta(days=31)
    )
    monitoring.run_monitoring()
    assert _status(profile) == Status.SUSPENDED

    confirm_licence(credential)  # a fresh check restores the lawyer and closes the flags
    assert _status(profile) == Status.VERIFIED
    assert not VerificationFlag.objects.filter(
        kind__in=["RECHECK_DUE", "RECHECK_OVERDUE"], resolved_at__isnull=True
    ).exists()


@pytest.mark.django_db
def test_automated_register_lookups_recheck_and_failures_change_nothing() -> None:
    _owner, _result, profile = _listed_professional("a@firm.test", "A Law")
    credential = profile.credentials.get()
    texas = Jurisdiction.objects.get(code="US-TX")
    ProfessionalCredential.objects.filter(pk=credential.pk).update(
        jurisdiction=texas, next_check_due=timezone.localdate()
    )

    class Broken:
        def lookup(self, credential):
            raise RuntimeError("register down")

    class Works:
        def lookup(self, credential):
            return registry.LookupResult(
                outcome="CONFIRMED",
                practicing_status="ACTIVE",
                name_matches=True,
                authority="State Bar of Texas",
                source_reference="api:24012345",
            )

    registry.register_provider("US-TX", Broken())
    try:
        monitoring.run_monitoring()
        assert _status(profile) == Status.VERIFIED
        assert not CredentialCheck.objects.filter(method="AUTOMATED").exists()

        registry.register_provider("US-TX", Works())
        monitoring.run_monitoring()
        credential.refresh_from_db()
        assert CredentialCheck.objects.filter(method="AUTOMATED").exists()
        assert credential.next_check_due > timezone.localdate()
    finally:
        registry._PROVIDERS.clear()


@pytest.mark.django_db
def test_expired_ids_suspend_and_id_images_are_deleted_after_the_retention_period() -> None:
    owner, result, profile = _unverified()
    api = _firm_client(owner, result.organization)
    api.post(reverse("verification-identity"), _identity_payload(), format="multipart")
    identity = IdentityVerification.objects.get(user=owner)
    services.review_identity(
        identity=identity,
        reviewer=verification_reviewer(),
        approve=True,
        document_authentic=True,
        name_matches=True,
        selfie_matches=True,
    )
    verify_lawyer(profile)
    assert _status(profile) == Status.VERIFIED

    IdentityVerification.objects.filter(pk=identity.pk).update(
        document_expires_at=timezone.localdate() - timedelta(days=1),
        reviewed_at=timezone.now() - timedelta(days=91),
    )
    result_counts = monitoring.run_monitoring()

    assert result_counts["identities_expired"] == 1
    assert result_counts["evidence_purged"] == 1
    assert _status(profile) == Status.SUSPENDED
    assert all(f.purged_at and not f.storage_key for f in identity.files.all())


@pytest.mark.django_db
def test_lawyers_verified_before_id_checks_keep_working_during_the_grace_period() -> None:
    _owner, _result, profile = _unverified()
    credential = _texas_licence(profile)
    confirm_licence(credential)
    LegalProfessional.objects.filter(pk=profile.pk).update(
        verification_status=Status.VERIFIED,
        verified_since=timezone.now(),
        verification_grace_until=timezone.localdate() + timedelta(days=10),
    )
    profile.refresh_from_db()
    assert services.refresh_verification(profile).status == Status.VERIFIED

    LegalProfessional.objects.filter(pk=profile.pk).update(
        verification_grace_until=timezone.localdate() - timedelta(days=1)
    )
    profile.refresh_from_db()
    assert services.refresh_verification(profile).status == Status.SUSPENDED


# --- firms -------------------------------------------------------------------------------------


@pytest.mark.django_db
def test_only_firm_admins_file_the_firm_and_staff_must_tick_every_check() -> None:
    owner, result, _profile = _unverified()
    attorney_role = Role.objects.get(organization=result.organization, key="attorney")
    member, _ = create_firm_member(
        organization=result.organization,
        created_by=owner,
        email="assoc@firm.test",
        first_name="Ann",
        last_name="Assoc",
        role=attorney_role,
    )
    payload = {
        "legal_name": "New Law LLP",
        "registration_number": "LLP-123",
        "registry_name": "Texas Secretary of State",
        "country": "US",
        "registered_address": "1 Main St, Austin, TX",
        "representative_title": "Managing partner",
        "attested": "true",
        "registration_certificate": _jpeg("cert.jpg"),
    }

    as_member = _firm_client(member.user, result.organization).post(
        reverse("verification-firm"), payload, format="multipart"
    )
    assert as_member.status_code == 403

    payload["registration_certificate"] = _jpeg("cert.jpg")
    as_owner = _firm_client(owner, result.organization).post(
        reverse("verification-firm"), payload, format="multipart"
    )
    assert as_owner.status_code == 201, as_owner.data

    firm = FirmVerification.objects.get()
    staff = verification_reviewer()
    with pytest.raises(ValidationError):
        services.review_firm(firm=firm, reviewer=staff, approve=True, registration_confirmed=True)
    services.review_firm(
        firm=firm,
        reviewer=staff,
        approve=True,
        registration_confirmed=True,
        address_confirmed=True,
        representative_authorized=True,
    )
    assert services.firm_is_verified(result.organization)


# --- staff dashboard ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_staff_dashboard_is_staff_only_and_evidence_access_is_audited() -> None:
    owner, result, profile = _unverified()
    api = _firm_client(owner, result.organization)
    api.post(reverse("verification-identity"), _identity_payload(), format="multipart")
    front = EvidenceFile.objects.get(kind=EvidenceFile.Kind.ID_FRONT)

    assert api.get(reverse("verification-staff-queue")).status_code == 403
    assert api.get(reverse("verification-staff-evidence", args=[front.id])).status_code == 403

    from apps.professionals.tests.test_professional_profile import _authenticated_client

    staff_api = _authenticated_client(verification_reviewer())
    queue = staff_api.get(reverse("verification-staff-queue")).data
    assert [row["name"] for row in queue["identities"]] == ["Ada Lovelace"]

    dossier = staff_api.get(reverse("verification-staff-dossier", args=[profile.id])).data
    assert dossier["identity"]["legal_last_name"] == "Lovelace"

    file_response = staff_api.get(reverse("verification-staff-evidence", args=[front.id]))
    assert file_response.status_code == 200
    assert file_response.content == JPEG
    assert file_response["Cache-Control"] == "no-store"
    assert AuditEvent.objects.filter(action="verification.evidence_opened").exists()

    identity = IdentityVerification.objects.get()
    reviewed = staff_api.post(
        reverse("verification-staff-identity-review", args=[identity.id]),
        {"approve": False, "note": "Photo is blurred; please send a clearer one."},
        format="json",
    )
    assert reviewed.status_code == 200
    assert _status(profile) == Status.REJECTED
