"""Contracts: templates, branding, drafting, sending, signing by client and firm, the signed PDF
with its certificate, declining, voiding and isolation between firms and clients."""

import base64
import io
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from PIL import Image

from apps.ai.tests.test_ai_security import _activate, _authenticated_client
from apps.clients.connect import connect_client_account, get_connect_code
from apps.clients.services import create_client
from apps.contracts.models import Contract, ContractEvent, ContractTemplate
from apps.contracts.rendering import fingerprint
from apps.documents.storage import get_storage_provider
from apps.matters.services import create_matter
from apps.organizations.services import create_organization

PASSWORD = "Strong-password-2026"  # noqa: S105 - test fixture
VALUES = {
    "effective_date": "2026-12-07",
    "scope_of_services": "Representation in the lease dispute with Harbor Rentals.",
    "fee_arrangement": "USD 250 per hour, billed monthly.",
    "retainer_amount": "USD 2,000",
    "governing_law": "the laws of the State of Texas",
}


def _png(color=(20, 40, 160)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (60, 20), color).save(buffer, format="PNG")
    return buffer.getvalue()


def _person(email, first="Dana", last="Client"):
    return get_user_model().objects.create_user(email, PASSWORD, first_name=first, last_name=last)


@pytest.fixture(autouse=True)
def _no_side_effects(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    with patch("apps.contracts.services.send_email"):
        yield


@pytest.fixture
def setup():
    lawyer = _person("lee@firm.test", "Lee", "Lawyer")
    firm = create_organization(owner=lawyer, name="Harbor Law", timezone="UTC")
    client = create_client(organization=firm.organization, created_by=lawyer, display_name="Dana")
    matter = create_matter(
        organization=firm.organization,
        created_by=lawyer,
        client=client,
        lead_lawyer=firm.membership,
        title="Lease dispute",
    )
    dana = _person("dana@example.test")
    connect_client_account(client=client, code=get_connect_code(dana).code, connected_by=lawyer)
    api = _authenticated_client(lawyer)
    _activate(api, firm.organization.id)
    starter = ContractTemplate.objects.get(organization=None, language="en")
    return {
        "lawyer": lawyer,
        "firm": firm,
        "client": client,
        "matter": matter,
        "dana": dana,
        "api": api,
        "dana_api": _authenticated_client(dana),
        "starter": starter,
    }


def _new_contract(s, **extra):
    response = s["api"].post(
        reverse("contract-list"),
        {
            "template_id": str(s["starter"].id),
            "client_id": str(s["client"].id),
            "matter_id": str(s["matter"].id),
            **extra,
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    return response.json()


def _action(api, contract_id, action, body=None, portal=False):
    name = "portal-contract-action" if portal else "contract-action"
    return api.post(reverse(name, args=[contract_id, action]), body or {}, format="json")


SIGNATURE = "data:image/png;base64," + base64.b64encode(_png((0, 0, 0))).decode()


@pytest.mark.django_db
def test_full_flow_draft_send_sign_and_certificate(setup) -> None:
    s = setup
    draft = _new_contract(s)
    assert draft["status"] == "DRAFT"
    assert "Effective date" in draft["preview"]["missing"]

    # Sending with blanks is refused and says what's missing.
    refused = _action(s["api"], draft["id"], "send")
    assert refused.status_code == 400 and "Effective date" in refused.json()["detail"]

    # Edit: fill values, rename a section, add a custom one, remove the retainer clause.
    sections = [sec for sec in draft["sections"] if sec["id"] != "retainer"]
    sections[1]["heading"] = "What we will do"
    sections.append({"id": "", "heading": "Parking", "body": "Parking is not included."})
    updated = (
        s["api"]
        .put(
            reverse("contract-detail", args=[draft["id"]]),
            {"values": VALUES, "sections": sections, "title": "Engagement - Lease dispute"},
            format="json",
        )
        .json()
    )
    assert updated["preview"]["missing"] == []
    assert "December 7, 2026" in updated["preview"]["sections"][0]["body"]
    assert updated["preview"]["sections"][1]["heading"] == "What we will do"
    assert all(section["id"] for section in updated["sections"])

    sent = _action(s["api"], draft["id"], "send").json()
    assert sent["status"] == "SENT" and len(sent["content_hash"]) == 64
    assert {signer["role"] for signer in sent["signers"]} == {"CLIENT", "FIRM"}
    # Locked once sent.
    locked = s["api"].put(
        reverse("contract-detail", args=[draft["id"]]), {"title": "Changed"}, format="json"
    )
    assert locked.status_code == 400

    # The client sees it, which is recorded once; then signs with consent + typed + drawn.
    portal = s["dana_api"].get(reverse("portal-contract-detail", args=[draft["id"]])).json()
    s["dana_api"].get(reverse("portal-contract-detail", args=[draft["id"]]))
    assert portal["my_status"] == "PENDING" and "agree" in portal["consent_text"]
    assert ContractEvent.objects.filter(contract_id=draft["id"], kind="VIEWED").count() == 1
    no_consent = _action(
        s["dana_api"], draft["id"], "sign", {"typed_name": "Dana Client", "consent": False}, True
    )
    assert no_consent.status_code == 400
    signed = _action(
        s["dana_api"],
        draft["id"],
        "sign",
        {"typed_name": "Dana Client", "consent": True, "signature_image": SIGNATURE},
        True,
    )
    assert signed.status_code == 200 and signed.json()["status"] == "SENT"
    again = _action(
        s["dana_api"], draft["id"], "sign", {"typed_name": "Dana", "consent": True}, True
    )
    assert again.status_code == 400

    # The firm countersigns: completed, PDF filed in the matter.
    done = _action(
        s["api"], draft["id"], "sign", {"typed_name": "Lee Lawyer", "consent": True}
    ).json()
    assert done["status"] == "COMPLETED"
    contract = Contract.objects.get(id=draft["id"])
    assert contract.signed_document is not None
    assert contract.signed_document.matter_id == s["matter"].id
    kinds = list(contract.events.values_list("kind", flat=True))
    assert kinds == ["CREATED", "SENT", "VIEWED", "SIGNED", "SIGNED", "COMPLETED"]

    pdf = s["dana_api"].get(reverse("portal-contract-pdf", args=[draft["id"]]))
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"
    body = b"".join(pdf.streaming_content) if hasattr(pdf, "streaming_content") else pdf.content
    assert body.startswith(b"%PDF")


@pytest.mark.django_db
def test_tampered_text_cannot_be_signed(setup) -> None:
    s = setup
    draft = _new_contract(s)
    s["api"].put(reverse("contract-detail", args=[draft["id"]]), {"values": VALUES}, format="json")
    _action(s["api"], draft["id"], "send")
    contract = Contract.objects.get(id=draft["id"])
    contract.rendered["sections"][0]["body"] = "Something else entirely."
    contract.save()
    assert fingerprint(contract.rendered) != contract.content_hash
    response = _action(
        s["dana_api"], draft["id"], "sign", {"typed_name": "Dana Client", "consent": True}, True
    )
    assert response.status_code == 400 and "changed" in response.json()["detail"]


@pytest.mark.django_db
def test_client_can_decline_and_firm_can_void(setup) -> None:
    s = setup
    first = _new_contract(s)
    s["api"].put(reverse("contract-detail", args=[first["id"]]), {"values": VALUES}, format="json")
    _action(s["api"], first["id"], "send")
    declined = _action(s["dana_api"], first["id"], "decline", {"reason": "Fees too high"}, True)
    assert declined.json()["status"] == "DECLINED"
    assert Contract.objects.get(id=first["id"]).status_reason == "Fees too high"

    second = _new_contract(s)
    voided = _action(s["api"], second["id"], "void", {"reason": "Wrong client"})
    assert voided.json()["status"] == "VOIDED"


@pytest.mark.django_db
def test_sending_needs_a_connected_client_account(setup) -> None:
    s = setup
    other = create_client(
        organization=s["firm"].organization, created_by=s["lawyer"], display_name="No account"
    )
    draft = _new_contract(s, client_id=str(other.id), matter_id=None)
    s["api"].put(reverse("contract-detail", args=[draft["id"]]), {"values": VALUES}, format="json")
    response = _action(s["api"], draft["id"], "send")
    assert response.status_code == 400 and "connected" in response.json()["detail"]


@pytest.mark.django_db
def test_isolation_between_firms_and_from_other_clients(setup) -> None:
    s = setup
    draft = _new_contract(s)
    s["api"].put(reverse("contract-detail", args=[draft["id"]]), {"values": VALUES}, format="json")

    # Drafts are invisible in the portal.
    assert s["dana_api"].get(reverse("portal-contract-list")).json() == []
    _action(s["api"], draft["id"], "send")
    assert len(s["dana_api"].get(reverse("portal-contract-list")).json()) == 1

    stranger = _authenticated_client(_person("stranger@example.test"))
    detail = stranger.get(reverse("portal-contract-detail", args=[draft["id"]]))
    assert detail.status_code == 404

    other_owner = _person("other@firm.test")
    other = create_organization(owner=other_owner, name="Other Firm", timezone="UTC")
    other_api = _authenticated_client(other_owner)
    _activate(other_api, other.organization.id)
    assert other_api.get(reverse("contract-detail", args=[draft["id"]])).status_code == 404
    assert other_api.get(reverse("contract-list")).json() == []


@pytest.mark.django_db
def test_templates_copy_edit_and_starters_stay_read_only(setup) -> None:
    s = setup
    api = s["api"]
    templates = api.get(reverse("contract-template-list")).json()
    assert {t["language"] for t in templates if t["is_starter"]} >= {"en", "fr", "es"}
    starter_id = str(s["starter"].id)
    edit_starter = api.put(
        reverse("contract-template-detail", args=[starter_id]),
        {"name": "Mine", "sections": [{"heading": "A", "body": "B"}]},
        format="json",
    )
    assert edit_starter.status_code == 400

    copy = api.post(reverse("contract-template-copy", args=[starter_id])).json()
    assert copy["is_starter"] is False
    edited = api.put(
        reverse("contract-template-detail", args=[copy["id"]]),
        {
            "name": "Our retainer",
            "sections": [{"heading": "Fees", "body": "{{hourly_rate}} per hour."}],
            "variables": [{"key": "hourly_rate", "label": "Hourly rate", "type": "money"}],
        },
        format="json",
    )
    assert edited.status_code == 200 and edited.json()["sections"][0]["id"]
    bad = api.put(
        reverse("contract-template-detail", args=[copy["id"]]),
        {"name": "X", "sections": [{"heading": "A", "body": "B"}], "variables": [{"key": "Bad"}]},
        format="json",
    )
    assert bad.status_code == 400


@pytest.mark.django_db
def test_branding_logo_and_colour(setup) -> None:
    api = setup["api"]
    logo = io.BytesIO(_png())
    logo.name = "logo.png"
    uploaded = api.post(reverse("contract-branding-logo"), {"logo": logo}, format="multipart")
    assert uploaded.status_code == 200 and uploaded.json()["has_logo"] is True
    image = api.get(reverse("contract-branding-logo"))
    assert image.status_code == 200 and image["Content-Type"] == "image/png"

    fake = io.BytesIO(b"<svg onload=alert(1)>")
    fake.name = "logo.png"
    assert api.post(reverse("contract-branding-logo"), {"logo": fake}).status_code == 400

    colour = api.put(
        reverse("contract-branding"),
        {"accent_color": "#0A7C66", "footer": "Harbor Law LLP"},
        format="json",
    )
    assert colour.json()["accent_color"] == "#0A7C66"
    assert (
        api.put(reverse("contract-branding"), {"accent_color": "red"}, format="json").status_code
        == 400
    )
    assert get_storage_provider()  # storage stays usable after uploads
