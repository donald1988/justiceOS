"""Celery task that runs the (currently text-only) extraction + chunking pipeline."""

from celery import shared_task

from apps.documents.models import DocumentVersion
from apps.documents.storage import get_storage_provider

from .extraction import get_text_extractor
from .services import chunk_document_version


@shared_task
def process_document_version(document_version_id) -> int:
    """Idempotent: a version that's already been extracted/chunked is left untouched."""
    version = (
        DocumentVersion.objects.filter(
            id=document_version_id,
            processing_status=DocumentVersion.ProcessingStatus.AVAILABLE,
        )
        .select_related("document")
        .first()
    )
    if version is None:
        return 0
    if not version.extracted_text:
        file_handle = get_storage_provider().open(key=version.storage_key)
        try:
            content = file_handle.read()
        finally:
            file_handle.close()
        text = get_text_extractor().extract(content_type=version.content_type, content=content)
        if text:
            version.extracted_text = text
            version.save(update_fields=["extracted_text"])
    if not version.extracted_text:
        return 0
    return chunk_document_version(version)
