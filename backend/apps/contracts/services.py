"""Contract lifecycle: draft -> sent (text locked + fingerprinted) -> signed by the client and the
firm -> completed (final PDF with signature certificate filed and shared). Every step is audited
in `ContractEvent` and the platform audit log."""

import base64
import binascii
import copy
import io
import uuid
from datetime import timedelta
from functools import partial

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_audit_event
from apps.clients.models import ClientPortalAccess
from apps.common.emails import send_email
from apps.documents.storage import get_storage_provider
from apps.organizations.models import OrganizationMembership

from .models import Contract, ContractEvent, ContractSigner, ContractTemplate, FirmBranding
from .rendering import (
    clean_values,
    fingerprint,
    render_contract,
    validate_sections,
    validate_variables,
)

MAX_SIGNATURE_BYTES = 200_000
MAX_LOGO_BYTES = 1_000_000
CONSENT_TEXT = {
    "en": "I agree to sign this document electronically and that my electronic signature is "
    "as legally binding as my handwritten signature.",
    "fr": "J'accepte de signer ce document électroniquement et que ma signature électronique "
    "m'engage comme ma signature manuscrite.",
    "es": "Acepto firmar este documento electrónicamente y que mi firma electrónica me obliga "
    "igual que mi firma manuscrita.",
}


def _full_name(user) -> str:
    return f"{user.first_name} {user.last_name}".strip() or user.email


def _event(contract, kind, *, actor=None, request_meta=None, **metadata) -> ContractEvent:
    meta = request_meta or {}
    return ContractEvent.objects.create(
        contract=contract,
        kind=kind,
        actor=actor,
        actor_name=_full_name(actor) if actor else "",
        ip_address=meta.get("ip"),
        user_agent=(meta.get("user_agent") or "")[:255],
        metadata=metadata,
    )


def _audit(action: str, contract: Contract, actor, **metadata) -> None:
    record_audit_event(
        action=action,
        resource_type="contract",
        resource_id=contract.id,
        organization_id=contract.organization_id,
        actor_id=actor.id if actor else None,
        metadata=metadata,
    )


# --- templates ----------------------------------------------------------------------------------


def _with_ids(sections: list[dict]) -> list[dict]:
    out = []
    for section in sections:
        item = {
            "id": str(section.get("id") or uuid.uuid4().hex[:8]),
            "heading": str(section.get("heading", ""))[:255],
            "body": str(section.get("body", "")),
        }
        out.append(item)
    return out


def save_template(
    *, organization, user, template: ContractTemplate | None = None, **fields
) -> ContractTemplate:
    sections = _with_ids(fields.get("sections", template.sections if template else []))
    variables = fields.get("variables", template.variables if template else [])
    validate_sections(sections)
    validate_variables(variables)
    if template is None:
        template = ContractTemplate(organization=organization, created_by=user)
    elif template.organization_id != organization.id:
        raise ValidationError("Starter templates can't be edited; copy one first.")
    template.name = str(fields.get("name", template.name)).strip()[:128]
    template.description = str(fields.get("description", template.description))[:255]
    template.language = str(fields.get("language", template.language or "en"))[:8]
    template.sections, template.variables = sections, variables
    if not template.name:
        raise ValidationError({"name": "Give the template a name."})
    template.save()
    return template


def copy_template(*, template: ContractTemplate, organization, user) -> ContractTemplate:
    return ContractTemplate.objects.create(
        organization=organization,
        created_by=user,
        name=template.name,
        description=template.description,
        language=template.language,
        sections=copy.deepcopy(template.sections),
        variables=copy.deepcopy(template.variables),
    )


# --- branding -----------------------------------------------------------------------------------


def branding_for(organization) -> FirmBranding:
    branding, _created = FirmBranding.objects.get_or_create(organization=organization)
    return branding


def update_branding(*, organization, user, accent_color=None, letterhead=None, footer=None):
    import re

    branding = branding_for(organization)
    if accent_color is not None:
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", accent_color):
            raise ValidationError({"accent_color": "Use a colour like #1F3A5F."})
        branding.accent_color = accent_color
    if letterhead is not None:
        branding.letterhead = str(letterhead)[:500]
    if footer is not None:
        branding.footer = str(footer)[:255]
    branding.save()
    record_audit_event(
        action="contract.branding_updated",
        resource_type="organization",
        resource_id=organization.id,
        organization_id=organization.id,
        actor_id=user.id,
    )
    return branding


def set_logo(*, organization, user, content: bytes) -> FirmBranding:
    """PNG or JPEG up to 1 MB, checked by actually decoding it (not by the file name)."""
    from PIL import Image, UnidentifiedImageError

    if len(content) > MAX_LOGO_BYTES:
        raise ValidationError("The logo must be 1 MB or smaller.")
    try:
        with Image.open(io.BytesIO(content)) as image:
            image_format = image.format
            image.verify()
    except (UnidentifiedImageError, OSError, SyntaxError) as error:
        raise ValidationError("Upload a PNG or JPEG image.") from error
    if image_format not in ("PNG", "JPEG"):
        raise ValidationError("Upload a PNG or JPEG image.")
    branding = branding_for(organization)
    storage = get_storage_provider()
    old_key = branding.logo_key
    branding.logo_key = storage.save(
        key=f"branding/{organization.id}/logo-{uuid.uuid4().hex[:8]}.{image_format.lower()}",
        content=content,
    )
    branding.logo_content_type = f"image/{image_format.lower()}"
    branding.save()
    if old_key:
        storage.delete(key=old_key)
    record_audit_event(
        action="contract.logo_updated",
        resource_type="organization",
        resource_id=organization.id,
        organization_id=organization.id,
        actor_id=user.id,
    )
    return branding


def remove_logo(*, organization) -> FirmBranding:
    branding = branding_for(organization)
    if branding.logo_key:
        get_storage_provider().delete(key=branding.logo_key)
    branding.logo_key, branding.logo_content_type = "", ""
    branding.save()
    return branding


# --- contracts ----------------------------------------------------------------------------------


@transaction.atomic
def create_contract(
    *, organization, client, template: ContractTemplate, created_by, matter=None, title=""
) -> Contract:
    if client.organization_id != organization.id or (
        matter is not None and matter.organization_id != organization.id
    ):
        raise ValidationError("Client or matter not found.")
    if template.organization_id not in (None, organization.id):
        raise ValidationError("Template not found.")
    contract = Contract.objects.create(
        organization=organization,
        client=client,
        matter=matter,
        template=template,
        title=(title or template.name)[:255],
        language=template.language,
        sections=copy.deepcopy(template.sections),
        variables=copy.deepcopy(template.variables),
        values={v["key"]: str(v.get("default", "")) for v in template.variables},
        created_by=created_by,
    )
    _event(contract, ContractEvent.Kind.CREATED, actor=created_by, template=template.name)
    _audit("contract.created", contract, created_by)
    return contract


def update_draft(*, contract: Contract, user, **fields) -> Contract:
    if contract.status != Contract.Status.DRAFT:
        raise ValidationError("Only a draft can be edited. Void it and start a new one.")
    if "sections" in fields:
        sections = _with_ids(fields["sections"])
        validate_sections(sections)
        contract.sections = sections
    if "variables" in fields:
        validate_variables(fields["variables"])
        contract.variables = fields["variables"]
    if "values" in fields:
        contract.values = clean_values(contract.variables, fields["values"])
    if "title" in fields:
        title = str(fields["title"]).strip()
        if not title:
            raise ValidationError({"title": "Give the contract a title."})
        contract.title = title[:255]
    if "language" in fields and fields["language"] in CONSENT_TEXT:
        contract.language = fields["language"]
    contract.save()
    return contract


@transaction.atomic
def send_contract(*, contract: Contract, sent_by, expires_in_days: int | None = 30) -> Contract:
    contract = Contract.objects.select_for_update().get(pk=contract.pk)
    if contract.status != Contract.Status.DRAFT:
        raise ValidationError("This contract was already sent.")
    rendered = render_contract(contract)
    if rendered["missing"]:
        raise ValidationError(f"Fill in before sending: {', '.join(rendered['missing'])}.")
    accesses = list(
        ClientPortalAccess.objects.filter(
            client=contract.client, is_active=True, user__is_active=True
        ).select_related("user")
    )
    if not accesses:
        raise ValidationError(
            "This client has no connected JusticeOS account to sign with. Connect their account "
            "from the Clients page first."
        )
    if not OrganizationMembership.objects.filter(
        organization_id=contract.organization_id, user=sent_by, is_active=True
    ).exists():
        raise ValidationError("Only a member of the firm can send this contract.")
    for access in accesses:
        ContractSigner.objects.create(
            contract=contract,
            role=ContractSigner.Role.CLIENT,
            user=access.user,
            name=_full_name(access.user),
            email=access.user.email,
        )
    ContractSigner.objects.create(
        contract=contract,
        role=ContractSigner.Role.FIRM,
        user=sent_by,
        name=_full_name(sent_by),
        email=sent_by.email,
    )
    contract.rendered = {key: rendered[key] for key in ("title", "language", "sections")}
    contract.content_hash = fingerprint(rendered)
    contract.status = Contract.Status.SENT
    contract.sent_at = timezone.now()
    contract.expires_at = (
        contract.sent_at + timedelta(days=expires_in_days) if expires_in_days else None
    )
    contract.save()
    _event(contract, ContractEvent.Kind.SENT, actor=sent_by, fingerprint=contract.content_hash)
    _audit("contract.sent", contract, sent_by, signers=len(accesses) + 1)

    from apps.notifications.services import notify_users

    firm = contract.organization.name
    notify_users(
        user_ids=[access.user_id for access in accesses],
        organization_id=contract.organization_id,
        kind="CONTRACT_SENT",
        params={"firm": firm, "title": contract.rendered["title"]},
        title=f"{firm} sent you a contract to sign",
        link=f"/portal/contracts/{contract.id}",
        resource_type="contract",
        resource_id=contract.id,
    )
    title = contract.rendered["title"]
    for access in accesses:
        transaction.on_commit(
            partial(send_email, key="contract.sent", user=access.user, firm=firm, title=title)
        )
    return contract


def _check_open(contract: Contract) -> None:
    if contract.status != Contract.Status.SENT:
        raise ValidationError("This contract is no longer open for signature.")
    if contract.expires_at and contract.expires_at < timezone.now():
        raise ValidationError("This signature request has expired. Ask the firm to resend it.")


def signer_for(contract: Contract, user, role: str | None = None) -> ContractSigner | None:
    signers = contract.signers.filter(user=user)
    if role:
        signers = signers.filter(role=role)
    return signers.first()


def record_view(*, contract: Contract, user, request_meta: dict) -> None:
    """First view per signer is recorded on the certificate (proof the document was opened)."""
    if contract.status != Contract.Status.SENT:
        return
    if contract.events.filter(kind=ContractEvent.Kind.VIEWED, actor=user).exists():
        return
    _event(contract, ContractEvent.Kind.VIEWED, actor=user, request_meta=request_meta)


def _decode_signature(data_url: str) -> str:
    """Accepts an empty value (typed signature only) or a PNG data URL up to 200 KB."""
    if not data_url:
        return ""
    prefix = "data:image/png;base64,"
    if not data_url.startswith(prefix):
        raise ValidationError("The drawn signature must be a PNG image.")
    try:
        raw = base64.b64decode(data_url[len(prefix) :], validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValidationError("The drawn signature could not be read.") from error
    if len(raw) > MAX_SIGNATURE_BYTES or not raw.startswith(b"\x89PNG"):
        raise ValidationError("The drawn signature could not be read.")
    return data_url


@transaction.atomic
def sign_contract(
    *,
    contract: Contract,
    user,
    role: str,
    typed_name: str,
    consent: bool,
    signature_image: str = "",
    request_meta: dict,
) -> Contract:
    contract = Contract.objects.select_for_update().get(pk=contract.pk)
    _check_open(contract)
    signer = signer_for(contract, user, role)
    if signer is None:
        raise ValidationError("You are not a signer of this contract.")
    if signer.status != ContractSigner.Status.PENDING:
        raise ValidationError("You already answered this signature request.")
    if consent is not True:
        raise ValidationError("Confirm that you agree to sign electronically.")
    typed_name = " ".join(str(typed_name).split())[:255]
    if len(typed_name) < 2:
        raise ValidationError("Type your full name to sign.")
    # The text being signed must be exactly the text that was sent.
    if fingerprint(contract.rendered) != contract.content_hash:
        raise ValidationError("This document changed since it was sent and can't be signed.")
    signer.typed_name = typed_name
    signer.signature_image = _decode_signature(signature_image)
    signer.consent_text = CONSENT_TEXT.get(contract.language, CONSENT_TEXT["en"])
    signer.status = ContractSigner.Status.SIGNED
    signer.signed_at = timezone.now()
    signer.ip_address = request_meta.get("ip")
    signer.user_agent = (request_meta.get("user_agent") or "")[:255]
    signer.signed_hash = contract.content_hash
    signer.save()
    _event(
        contract,
        ContractEvent.Kind.SIGNED,
        actor=user,
        request_meta=request_meta,
        role=role,
        typed_name=typed_name,
        fingerprint=contract.content_hash,
    )
    _audit("contract.signed", contract, user, role=role)
    if not contract.signers.exclude(status=ContractSigner.Status.SIGNED).exists():
        _complete(contract, user)
    else:
        from apps.notifications.services import notify_users

        waiting = contract.signers.filter(status=ContractSigner.Status.PENDING)
        notify_users(
            user_ids=list(waiting.values_list("user_id", flat=True)),
            organization_id=contract.organization_id,
            kind="CONTRACT_SIGNED",
            params={"name": signer.name, "title": contract.rendered["title"]},
            title=f"{signer.name} signed {contract.rendered['title']}",
            link=_link_for(contract, waiting.first()),
            resource_type="contract",
            resource_id=contract.id,
        )
    return contract


def _link_for(contract: Contract, signer: ContractSigner | None) -> str:
    if signer is not None and signer.role == ContractSigner.Role.CLIENT:
        return f"/portal/contracts/{contract.id}"
    return f"/contracts/{contract.id}"


def _complete(contract: Contract, user) -> None:
    from apps.notifications.services import notify_users

    from .pdf import build_pdf

    contract.status = Contract.Status.COMPLETED
    contract.completed_at = timezone.now()
    contract.save(update_fields=["status", "completed_at", "updated_at"])
    _event(contract, ContractEvent.Kind.COMPLETED, actor=None, fingerprint=contract.content_hash)
    content = build_pdf(contract, contract.rendered)
    filename = f"{contract.rendered['title'][:80]} - signed.pdf"
    contract.signed_pdf_key = get_storage_provider().save(
        key=f"contracts/{contract.organization_id}/{contract.id}.pdf", content=content
    )
    if contract.matter is not None:
        from apps.documents.services import upload_document

        document = upload_document(
            organization=contract.organization,
            matter=contract.matter,
            uploaded_by=contract.created_by,
            title=filename[:-4],
            original_filename=filename,
            content_type="application/pdf",
            content=content,
            category="CONTRACTS",
        )
        contract.signed_document = document
    contract.save(update_fields=["signed_pdf_key", "signed_document", "updated_at"])
    _audit("contract.completed", contract, user)
    signers = list(contract.signers.all())
    notify_users(
        user_ids=[signer.user_id for signer in signers],
        organization_id=contract.organization_id,
        kind="CONTRACT_COMPLETED",
        params={"title": contract.rendered["title"]},
        title=f"{contract.rendered['title']} is signed by everyone",
        link="",
        resource_type="contract",
        resource_id=contract.id,
    )
    title = contract.rendered["title"]
    for signer in signers:
        transaction.on_commit(
            partial(send_email, key="contract.completed", user=signer.user, title=title)
        )


@transaction.atomic
def decline_contract(*, contract: Contract, user, reason: str, request_meta: dict) -> Contract:
    contract = Contract.objects.select_for_update().get(pk=contract.pk)
    _check_open(contract)
    signer = signer_for(contract, user, ContractSigner.Role.CLIENT)
    if signer is None or signer.status != ContractSigner.Status.PENDING:
        raise ValidationError("You can't decline this contract.")
    signer.status = ContractSigner.Status.DECLINED
    signer.decline_reason = str(reason)[:500]
    signer.save(update_fields=["status", "decline_reason"])
    contract.status = Contract.Status.DECLINED
    contract.status_reason = signer.decline_reason
    contract.save(update_fields=["status", "status_reason", "updated_at"])
    _event(contract, ContractEvent.Kind.DECLINED, actor=user, request_meta=request_meta)
    _audit("contract.declined", contract, user)
    from apps.notifications.services import notify_organization

    notify_organization(
        organization_id=contract.organization_id,
        permission_code="contract.manage",
        exclude_matter_id=contract.matter_id,
        kind="CONTRACT_DECLINED",
        params={"name": signer.name, "title": contract.rendered["title"]},
        title=f"{signer.name} declined {contract.rendered['title']}",
        link=f"/contracts/{contract.id}",
        resource_type="contract",
        resource_id=contract.id,
    )
    title, name = contract.rendered["title"], signer.name
    transaction.on_commit(
        lambda: send_email(
            key="contract.declined", user=contract.created_by, title=title, name=name
        )
    )
    return contract


@transaction.atomic
def void_contract(*, contract: Contract, user, reason: str = "") -> Contract:
    contract = Contract.objects.select_for_update().get(pk=contract.pk)
    if contract.status not in (Contract.Status.DRAFT, Contract.Status.SENT):
        raise ValidationError("Only a draft or a contract awaiting signature can be voided.")
    was_sent = contract.status == Contract.Status.SENT
    contract.status = Contract.Status.VOIDED
    contract.status_reason = str(reason)[:500]
    contract.save(update_fields=["status", "status_reason", "updated_at"])
    _event(contract, ContractEvent.Kind.VOIDED, actor=user, reason=contract.status_reason)
    _audit("contract.voided", contract, user)
    if was_sent:
        from apps.notifications.services import notify_users

        notify_users(
            user_ids=list(
                contract.signers.filter(role=ContractSigner.Role.CLIENT).values_list(
                    "user_id", flat=True
                )
            ),
            organization_id=contract.organization_id,
            kind="CONTRACT_VOIDED",
            params={"firm": contract.organization.name, "title": contract.rendered["title"]},
            title=f"{contract.organization.name} withdrew {contract.rendered['title']}",
            link="/portal",
            resource_type="contract",
            resource_id=contract.id,
        )
    return contract
