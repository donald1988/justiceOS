import hashlib
import re
from urllib.parse import quote

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.audit.services import record_audit_event
from apps.clients.models import Client
from apps.common.services import dispatch_task, record_outbox_event
from apps.matters.models import Matter
from apps.organizations.models import Organization

from .models import Document, DocumentShare, DocumentTemplate, DocumentVersion
from .scanning import ScanResult, get_malware_scanner
from .storage import get_storage_provider

_UNSAFE_HEADER_CHARS = re.compile(r'[\r\n"]')


def content_disposition_header(filename: str) -> str:
    """Strips CR/LF/quote characters to prevent HTTP header injection via an untrusted filename."""
    safe_name = _UNSAFE_HEADER_CHARS.sub("", filename) or "document"
    encoded_name = quote(safe_name)
    return f"attachment; filename=\"{safe_name}\"; filename*=UTF-8''{encoded_name}"


def _create_version(
    *, document: Document, uploaded_by, original_filename: str, content_type: str, content: bytes
) -> DocumentVersion:
    version_number = (
        document.versions.aggregate(Max("version_number"))["version_number__max"] or 0
    ) + 1
    checksum = hashlib.sha256(content).hexdigest()
    storage_key = (
        f"documents/{document.organization_id}/{document.id}/v{version_number}-{original_filename}"
    )
    get_storage_provider().save(key=storage_key, content=content)
    version = DocumentVersion.objects.create(
        document=document,
        version_number=version_number,
        storage_key=storage_key,
        original_filename=original_filename,
        content_type=content_type,
        size_bytes=len(content),
        checksum_sha256=checksum,
        uploaded_by=uploaded_by,
    )
    scan_result = get_malware_scanner().scan(content)
    version.scan_result = scan_result
    version.processing_status = (
        DocumentVersion.ProcessingStatus.AVAILABLE
        if scan_result == ScanResult.CLEAN
        else DocumentVersion.ProcessingStatus.REJECTED
    )
    version.save(update_fields=["scan_result", "processing_status"])
    record_audit_event(
        action="document.scan_completed",
        resource_type="document_version",
        resource_id=version.id,
        organization_id=document.organization_id,
        actor_id=uploaded_by.id,
        success=scan_result == ScanResult.CLEAN,
        sensitivity="HIGH" if scan_result != ScanResult.CLEAN else "INTERNAL",
        metadata={"scan_result": scan_result},
    )
    if version.processing_status == DocumentVersion.ProcessingStatus.AVAILABLE:
        # Function-local import: apps.ai depends on apps.documents, never the other way around.
        from apps.ai.tasks import process_document_version

        transaction.on_commit(lambda: dispatch_task(process_document_version, version.id))
    return version


@transaction.atomic
def upload_document(
    *,
    organization: Organization,
    matter: Matter,
    uploaded_by,
    title: str,
    original_filename: str,
    content_type: str,
    content: bytes,
    category: str = Document.Category.OTHER,
    classification: str = Document.Classification.CONFIDENTIAL,
) -> Document:
    if matter.organization_id != organization.id:
        raise ValidationError("Matter does not belong to this organization.")
    document = Document.objects.create(
        organization=organization,
        matter=matter,
        title=title,
        category=category,
        classification=classification,
        uploaded_by=uploaded_by,
    )
    _create_version(
        document=document,
        uploaded_by=uploaded_by,
        original_filename=original_filename,
        content_type=content_type,
        content=content,
    )
    record_audit_event(
        action="document.uploaded",
        resource_type="document",
        resource_id=document.id,
        organization_id=organization.id,
        actor_id=uploaded_by.id,
    )
    record_outbox_event(
        event_type="document.uploaded",
        resource_type="document",
        resource_id=document.id,
        organization_id=organization.id,
        actor_id=uploaded_by.id,
        payload={"document_id": str(document.id)},
    )
    return document


@transaction.atomic
def add_document_version(
    *, document: Document, uploaded_by, original_filename: str, content_type: str, content: bytes
) -> DocumentVersion:
    return _create_version(
        document=document,
        uploaded_by=uploaded_by,
        original_filename=original_filename,
        content_type=content_type,
        content=content,
    )


@transaction.atomic
def share_document_with_client(*, document: Document, client: Client, shared_by) -> DocumentShare:
    if client.organization_id != document.organization_id:
        raise ValidationError("Client does not belong to this document's organization.")
    share, _ = DocumentShare.objects.update_or_create(
        document=document,
        client=client,
        membership=None,
        defaults={"is_active": True, "shared_by": shared_by, "revoked_at": None},
    )
    record_audit_event(
        action="document.shared",
        resource_type="document_share",
        resource_id=share.id,
        organization_id=document.organization_id,
        actor_id=shared_by.id,
    )
    return share


@transaction.atomic
def revoke_document_share(*, share: DocumentShare, revoked_by) -> DocumentShare:
    share.is_active = False
    share.revoked_at = timezone.now()
    share.save(update_fields=["is_active", "revoked_at"])
    record_audit_event(
        action="document.share_revoked",
        resource_type="document_share",
        resource_id=share.id,
        organization_id=share.document.organization_id,
        actor_id=revoked_by.id,
    )
    return share


@transaction.atomic
def create_document_template(
    *,
    organization: Organization,
    created_by,
    title: str,
    category: str,
    description: str,
    body_text: str,
    practice_area=None,
) -> DocumentTemplate:
    template = DocumentTemplate.objects.create(
        organization=organization,
        created_by=created_by,
        title=title,
        category=category,
        description=description,
        body_text=body_text,
        practice_area=practice_area,
    )
    record_audit_event(
        action="document.template_created",
        resource_type="document_template",
        resource_id=template.id,
        organization_id=organization.id,
        actor_id=created_by.id,
    )
    return template


def apply_document_template(
    *, template: DocumentTemplate, matter: Matter, applied_by, title: str = ""
) -> Document:
    """Turns a reusable template into a real matter document in one step."""
    if matter.organization_id != template.organization_id:
        raise ValidationError("Matter does not belong to this organization.")
    document_title = title or template.title
    return upload_document(
        organization=matter.organization,
        matter=matter,
        uploaded_by=applied_by,
        title=document_title,
        original_filename=f"{document_title}.txt",
        content_type="text/plain",
        content=template.body_text.encode("utf-8"),
        category=template.category,
        classification=Document.Classification.INTERNAL,
    )
