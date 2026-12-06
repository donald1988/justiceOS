"""Firm administration: members and seats, offboarding, roles and permissions, invitations,
the two-factor policy, and the rules that stop an admin from locking the firm out or escalating."""

from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import MFAConfiguration, UserSession
from apps.ai.tests.test_ai_security import _activate, _authenticated_client
from apps.billing.models import SubscriptionPlan
from apps.clients.services import create_client
from apps.matters.models import Matter
from apps.matters.services import create_matter
from apps.organizations.models import OrganizationInvitation, OrganizationMembership, Role
from apps.organizations.services import create_firm_member, create_organization

PASSWORD = "Strong-password-2026"  # noqa: S105 - test fixture


@pytest.fixture(autouse=True)
def _quiet_email():
    with (
        patch("apps.organizations.services.send_email"),
        patch("apps.accounts.services.send_email"),
    ):
        yield


@pytest.fixture
def firm():
    SubscriptionPlan.objects.filter(code="FREE").update(seat_limit=None)
    owner = get_user_model().objects.create_user(
        "owner@firm.test", PASSWORD, first_name="Olivia", last_name="Owner"
    )
    result = create_organization(owner=owner, name="Admin Firm", timezone="UTC")
    attorney_role = Role.objects.get(organization=result.organization, key="attorney")
    associate, _token = create_firm_member(
        organization=result.organization,
        created_by=owner,
        email="assoc@firm.test",
        first_name="Ari",
        last_name="Associate",
        role=attorney_role,
    )
    api = _authenticated_client(owner)
    _activate(api, result.organization.id)
    return {
        "owner": owner,
        "org": result.organization,
        "owner_membership": result.membership,
        "associate": associate,
        "attorney_role": attorney_role,
        "owner_role": result.membership.role,
        "api": api,
    }


def _api_for(membership):
    api = _authenticated_client(membership.user)
    _activate(api, membership.organization_id)
    return api


def _action(api, membership, action, body=None):
    url = reverse("firm-admin-member-action", args=[membership.id, action])
    return api.post(url, body or {}, format="json")


@pytest.mark.django_db
def test_overview_and_members_show_seats_mfa_and_open_matters(firm) -> None:
    overview = firm["api"].get(reverse("firm-admin-overview")).json()
    assert overview["seats"]["used"] == 2 and overview["is_owner"] is True
    assert overview["capabilities"]["manage_members"] is True
    members = firm["api"].get(reverse("firm-admin-members")).json()
    assert {m["email"] for m in members} == {"owner@firm.test", "assoc@firm.test"}
    me = next(m for m in members if m["is_me"])
    assert me["role"]["key"] == "firm_owner" and me["has_mfa"] is False


@pytest.mark.django_db
def test_attorneys_have_no_admin_access(firm) -> None:
    api = _api_for(firm["associate"])
    assert api.get(reverse("firm-admin-overview")).status_code == 403
    assert api.get(reverse("firm-admin-members")).status_code == 403
    assert _action(api, firm["owner_membership"], "deactivate").status_code == 403


@pytest.mark.django_db
def test_the_last_owner_cannot_be_removed_or_demoted(firm) -> None:
    api, owner = firm["api"], firm["owner_membership"]
    assert _action(api, owner, "deactivate").status_code == 400  # can't deactivate yourself
    demote = api.patch(
        reverse("firm-admin-member", args=[owner.id]),
        {"role_id": str(firm["attorney_role"].id)},
        format="json",
    )
    assert demote.status_code == 400 and "at least one active owner" in demote.json()["detail"]

    # With a second owner, demoting the first becomes possible.
    promote = api.patch(
        reverse("firm-admin-member", args=[firm["associate"].id]),
        {"role_id": str(firm["owner_role"].id)},
        format="json",
    )
    assert promote.status_code == 200
    assert (
        api.patch(
            reverse("firm-admin-member", args=[owner.id]),
            {"role_id": str(firm["attorney_role"].id)},
            format="json",
        ).status_code
        == 200
    )


@pytest.mark.django_db
def test_offboarding_transfers_open_matters_and_ends_sessions(firm) -> None:
    client = create_client(organization=firm["org"], created_by=firm["owner"], display_name="C")
    matter = create_matter(
        organization=firm["org"],
        created_by=firm["owner"],
        client=client,
        lead_lawyer=firm["associate"],
        title="Open matter",
    )
    UserSession.objects.create(user=firm["associate"].user, session_key="s" * 32)

    refused = _action(firm["api"], firm["associate"], "deactivate")
    assert refused.status_code == 400 and "open matter" in refused.json()["detail"]

    done = _action(
        firm["api"],
        firm["associate"],
        "deactivate",
        {"transfer_to": str(firm["owner_membership"].id)},
    )
    assert done.status_code == 200 and done.json()["is_active"] is False
    matter.refresh_from_db()
    assert matter.lead_lawyer_id == firm["owner_membership"].id
    assert not UserSession.objects.filter(
        user=firm["associate"].user, revoked_at__isnull=True
    ).exists()
    assert firm["api"].get(reverse("firm-admin-overview")).json()["seats"]["used"] == 1

    # Reactivation respects the seat limit.
    SubscriptionPlan.objects.filter(code="FREE").update(seat_limit=1)
    assert _action(firm["api"], firm["associate"], "reactivate").status_code == 400
    SubscriptionPlan.objects.filter(code="FREE").update(seat_limit=None)
    assert _action(firm["api"], firm["associate"], "reactivate").json()["is_active"] is True
    assert Matter.objects.filter(lead_lawyer=firm["owner_membership"]).count() == 1


@pytest.mark.django_db
def test_custom_roles_from_presets_and_no_privilege_escalation(firm) -> None:
    api = firm["api"]
    data = api.get(reverse("firm-admin-roles")).json()
    assert {preset["key"] for preset in data["presets"]} >= {"paralegal", "billing"}
    assert any(group["key"] == "billing" for group in data["catalog"])

    created = api.post(
        reverse("firm-admin-roles"),
        {"name": "Paralegal", "permissions": ["client.view", "document.upload"]},
        format="json",
    )
    assert created.status_code == 201 and created.json()["permissions"] == [
        "client.view",
        "document.upload",
    ]
    role_id = created.json()["id"]
    assert (
        api.post(reverse("firm-admin-roles"), {"name": "paralegal"}, format="json").status_code
        == 400
    )
    assert (
        api.put(
            reverse("firm-admin-role", args=[firm["owner_role"].id]),
            {"name": "Owner", "permissions": []},
            format="json",
        ).status_code
        == 400
    )

    # An admin who holds role_assign but not billing can't create a billing role.
    delegate_role = Role.objects.create(organization=firm["org"], key="ops", name="Ops")
    from apps.organizations.models import Permission, RolePermission

    for code in ("user.role_assign", "user.invite", "client.view"):
        RolePermission.objects.create(
            role=delegate_role, permission=Permission.objects.get(code=code)
        )
    OrganizationMembership.objects.filter(id=firm["associate"].id).update(role=delegate_role)
    delegate = _api_for(firm["associate"])
    escalate = delegate.post(
        reverse("firm-admin-roles"),
        {"name": "Sneaky", "permissions": ["billing.invoice_manage"]},
        format="json",
    )
    assert escalate.status_code == 400
    to_owner = delegate.patch(
        reverse("firm-admin-member", args=[firm["associate"].id]),
        {"role_id": str(firm["owner_role"].id)},
        format="json",
    )
    assert to_owner.status_code == 400

    # A role in use can't be deleted; an unused one can.
    OrganizationMembership.objects.filter(id=firm["associate"].id).update(role_id=role_id)
    assert api.delete(reverse("firm-admin-role", args=[role_id])).status_code == 400
    OrganizationMembership.objects.filter(id=firm["associate"].id).update(
        role=firm["attorney_role"]
    )
    assert api.delete(reverse("firm-admin-role", args=[role_id])).status_code == 204


@pytest.mark.django_db
def test_invitations_are_emailed_listed_replaced_and_revoked(firm) -> None:
    api = firm["api"]
    with patch("apps.organizations.services.send_email") as email:
        from django.test import TestCase

        with TestCase.captureOnCommitCallbacks(execute=True):
            sent = api.post(
                reverse("firm-admin-invitations"),
                {"email": "New@Firm.test", "role_id": str(firm["attorney_role"].id)},
                format="json",
            )
    assert sent.status_code == 201
    assert email.call_args.kwargs["key"] == "organization.invitation"
    assert "/join?token=" in email.call_args.kwargs["link"]
    api.post(
        reverse("firm-admin-invitations"),
        {"email": "new@firm.test", "role_id": str(firm["attorney_role"].id)},
        format="json",
    )
    pending = [i for i in api.get(reverse("firm-admin-invitations")).json() if not i["is_expired"]]
    assert len(pending) == 1  # the resend replaced the first one
    assert (
        api.post(
            reverse("firm-admin-invitations"),
            {"email": "assoc@firm.test", "role_id": str(firm["attorney_role"].id)},
            format="json",
        ).status_code
        == 400
    )
    revoked = api.delete(reverse("firm-admin-invitation", args=[pending[0]["id"]]))
    assert revoked.status_code == 204
    assert not OrganizationInvitation.objects.filter(
        email="new@firm.test", accepted_at__isnull=True, expires_at__gt=timezone.now()
    ).exists()


@pytest.mark.django_db
def test_two_factor_policy_blocks_members_without_it(firm) -> None:
    api = firm["api"]
    refused = api.put(reverse("firm-admin-security"), {"require_mfa": True}, format="json")
    assert refused.status_code == 400 and "your own account first" in refused.json()["detail"]

    MFAConfiguration.objects.create(
        user=firm["owner"], encrypted_totp_secret="x", is_confirmed=True
    )
    assert api.put(reverse("firm-admin-security"), {"require_mfa": True}, format="json").json() == {
        "require_mfa": True
    }
    # The associate (no 2FA) can no longer open the workspace, and is told why.
    associate_api = _authenticated_client(firm["associate"].user)
    response = associate_api.put(
        reverse("organization-active"), {"organization_id": str(firm["org"].id)}, format="json"
    )
    assert response.status_code == 403 and response.json()["code"] == "mfa_required"
    memberships = associate_api.get(reverse("organization-memberships")).json()
    assert memberships[0]["mfa_required"] is True
    # The owner (with 2FA) keeps working.
    assert api.get(reverse("firm-admin-members")).status_code == 200


@pytest.mark.django_db
def test_admin_creates_a_lawyer_who_signs_in_with_a_temporary_password(firm) -> None:
    from rest_framework.test import APIClient

    created = firm["api"].post(
        reverse("firm-admin-members"),
        {
            "email": "temp@firm.test",
            "first_name": "Tia",
            "last_name": "Temp",
            "role_id": str(firm["attorney_role"].id),
            "temporary_password": "Temporary-pass-2026",
        },
        format="json",
    )
    assert created.status_code == 201 and created.json()["is_active"] is True
    weak = firm["api"].post(
        reverse("firm-admin-members"),
        {
            "email": "weak@firm.test",
            "first_name": "W",
            "role_id": str(firm["attorney_role"].id),
            "temporary_password": "123",
        },
        format="json",
    )
    assert weak.status_code == 400

    client = APIClient()
    login = client.post(
        reverse("login"),
        {"email": "temp@firm.test", "password": "Temporary-pass-2026"},
        format="json",
    )
    assert login.status_code == 200 and login.json()["user"]["must_change_password"] is True
    wrong = client.post(
        reverse("password-change"),
        {"current_password": "nope", "new_password": "My-own-password-2026"},
        format="json",
    )
    assert wrong.status_code == 400
    changed = client.post(
        reverse("password-change"),
        {"current_password": "Temporary-pass-2026", "new_password": "My-own-password-2026"},
        format="json",
    )
    assert changed.status_code == 200 and changed.json()["user"]["must_change_password"] is False
    # Still signed in after the change.
    assert client.get(reverse("session")).status_code == 200


@pytest.mark.django_db
def test_memberships_expose_permissions_for_role_based_views(firm) -> None:
    associate_api = _authenticated_client(firm["associate"].user)
    permissions = associate_api.get(reverse("organization-memberships")).json()[0]["permissions"]
    assert "client.view" in permissions and "user.invite" not in permissions


@pytest.mark.django_db
def test_compliance_report_flags_licences_and_walls(firm) -> None:
    from datetime import timedelta

    from apps.matters.services import create_ethical_wall
    from apps.professionals.models import LegalProfessional, ProfessionalCredential

    profile = LegalProfessional.objects.filter(user=firm["associate"].user).first()
    if profile is None:
        from apps.professionals.models import ProfessionalType

        profile = LegalProfessional.objects.create(
            organization=firm["org"],
            user=firm["associate"].user,
            professional_type=ProfessionalType.objects.first(),
        )
    credential = ProfessionalCredential.objects.create(
        legal_professional=profile,
        jurisdiction_label="Texas",
        identifier="TX-1",
        expires_at=timezone.localdate() + timedelta(days=20),
    )
    ProfessionalCredential.objects.filter(id=credential.id).update(status="VERIFIED")
    client = create_client(organization=firm["org"], created_by=firm["owner"], display_name="C")
    matter = create_matter(
        organization=firm["org"],
        created_by=firm["owner"],
        client=client,
        lead_lawyer=firm["owner_membership"],
        title="Screened",
    )
    create_ethical_wall(
        matter=matter,
        reason="Former client conflict",
        created_by=firm["owner"],
        membership_ids=[firm["associate"].id],
    )
    report = firm["api"].get(reverse("firm-admin-compliance")).json()
    people = {person["name"]: person for person in report["people"]}
    assert people["Ari Associate"]["licence"] == "expiring"
    assert people["Olivia Owner"]["licence"] == "missing"
    assert report["ethical_walls"][0]["screened"] == ["Ari Associate"]


@pytest.mark.django_db
def test_email_verification_link_and_resend(firm) -> None:
    from rest_framework.test import APIClient

    from apps.accounts.services import register_user

    with (
        patch("apps.accounts.services.send_email") as email,
        TestCase.captureOnCommitCallbacks(execute=True),
    ):
        user, first_token = register_user(email="verify@example.test", password=PASSWORD)
    assert "/verify-email?token=" in email.call_args.kwargs["link"]

    api = _authenticated_client(user)
    with patch("apps.accounts.services.send_email"):
        resent = api.post(reverse("verify-email-resend"))
    assert resent.status_code == 200
    # The earlier link stops working once a new one is sent.
    anon = APIClient()
    assert (
        anon.post(reverse("verify-email"), {"token": first_token}, format="json").status_code == 400
    )
    new_token = resent.json().get("verification_token")
    if new_token:  # returned in DEBUG only
        assert (
            anon.post(reverse("verify-email"), {"token": new_token}, format="json").status_code
            == 200
        )
        user.refresh_from_db()
        assert user.is_email_verified
