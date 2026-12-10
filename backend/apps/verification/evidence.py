"""Encrypted storage for verification evidence (ID images, selfies, certificates).

Files are encrypted before they reach storage, so a leaked bucket or backup shows nothing
readable. Only platform staff can open them (views.StaffEvidenceView), every opening is
audited, and ID images are deleted once the review is over (monitoring.purge_identity_evidence).
"""

import base64
import hashlib
import hmac
import uuid

from cryptography.fernet import Fernet
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.documents.scanning import ScanResult, get_malware_scanner
from apps.documents.storage import get_storage_provider

from .models import EvidenceFile

MAX_EVIDENCE_BYTES = 10 * 1024 * 1024
# Images for IDs and selfies; PDFs too for certificates and letters.
IMAGE_TYPES = {
    b"\xff\xd8\xff": "image/jpeg",
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"RIFF": "image/webp",
}
PDF_SIGNATURE = b"%PDF-"


def _key_material() -> bytes:
    configured = getattr(settings, "VERIFICATION_ENCRYPTION_KEY", "")
    if configured:
        return configured.encode()
    # Derived from the secret key with its own label, so it never equals the MFA key.
    digest = hashlib.sha256(f"justiceos-verification:{settings.SECRET_KEY}".encode()).digest()
    return base64.urlsafe_b64encode(digest)


def _fernet() -> Fernet:
    return Fernet(_key_material())


def keyed_hash(value: str) -> str:
    """Stable fingerprint of a document number: lets us find reuse without storing it."""
    normalized = "".join(ch for ch in value.upper() if ch.isalnum())
    return hmac.new(_key_material(), normalized.encode(), hashlib.sha256).hexdigest()


def sniff_content_type(head: bytes, *, allow_pdf: bool) -> str:
    for signature, content_type in IMAGE_TYPES.items():
        if head.startswith(signature):
            return content_type
    if allow_pdf and head.startswith(PDF_SIGNATURE):
        return "application/pdf"
    allowed = "a JPEG, PNG or WebP photo" + (" or a PDF" if allow_pdf else "")
    raise ValidationError(f"Send {allowed}.")


def store_evidence(*, upload, kind: str, uploaded_by, allow_pdf: bool = True, **subject):
    """Check, encrypt and store one uploaded file; `subject` is identity=, credential= or firm=."""
    content = upload.read()
    if not content:
        raise ValidationError("The file is empty.")
    if len(content) > MAX_EVIDENCE_BYTES:
        raise ValidationError("Files must be 10 MB or smaller.")
    content_type = sniff_content_type(content[:16], allow_pdf=allow_pdf)
    if get_malware_scanner().scan(content) != ScanResult.CLEAN:
        raise ValidationError("This file was blocked by the virus scanner.")
    key = f"verification/{uuid.uuid4()}.bin"
    stored_key = get_storage_provider().save(key=key, content=_fernet().encrypt(content))
    return EvidenceFile.objects.create(
        kind=kind,
        storage_key=stored_key,
        filename=(getattr(upload, "name", "") or kind.lower())[:255],
        content_type=content_type,
        size=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
        uploaded_by=uploaded_by,
        **subject,
    )


def read_evidence(evidence: EvidenceFile) -> bytes:
    if evidence.purged_at or not evidence.storage_key:
        raise FileNotFoundError("This file was deleted after the review.")
    with get_storage_provider().open(key=evidence.storage_key) as handle:
        return _fernet().decrypt(handle.read())


def purge_evidence(evidence: EvidenceFile) -> None:
    if evidence.storage_key:
        get_storage_provider().delete(key=evidence.storage_key)
    evidence.storage_key = ""
    evidence.purged_at = timezone.now()
    evidence.save(update_fields=["storage_key", "purged_at"])
