"""Text extraction for text-native documents (plain text, PDF text layer, DOCX).

Scanned/image-only documents still need an OCR provider (blocked on a vendor decision per
docs/rag-production-plan.md); for those, extraction returns "" — which simply means the version
never gets `SearchChunk` rows (visible via `DocumentVersion.extracted_text` staying empty), not
an error.

PDF pages are joined with PAGE_BREAK (form feed) so chunking can recover page numbers from
character offsets without storing any per-page copy of the privileged text.
"""

import io
import logging
from typing import Protocol

logger = logging.getLogger(__name__)

PAGE_BREAK = "\f"

TEXT_CONTENT_TYPES = {"text/plain", "text/markdown", "text/csv"}
PDF_CONTENT_TYPES = {"application/pdf"}
DOCX_CONTENT_TYPES = {
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
SUPPORTED_CONTENT_TYPES = TEXT_CONTENT_TYPES | PDF_CONTENT_TYPES | DOCX_CONTENT_TYPES

# Hard ceiling so a hostile or enormous upload can't balloon a DB row / chunk count.
MAX_EXTRACTED_CHARS = 2_000_000


class TextExtractor(Protocol):
    def extract(self, *, content_type: str, content: bytes) -> str: ...


def _extract_pdf(content: bytes) -> str:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            # Password-protected PDFs can't be read without the password; an empty-password
            # decrypt covers the common "owner-password only" case.
            if not reader.decrypt(""):
                return ""
        pages = [(page.extract_text() or "").replace(PAGE_BREAK, " ") for page in reader.pages]
    except Exception:  # untrusted input: any parser failure means "no text layer"
        logger.warning("PDF text extraction failed", exc_info=True)
        return ""
    if not any(page.strip() for page in pages):
        return ""  # image-only PDF: needs OCR, not text-layer extraction
    return PAGE_BREAK.join(pages)


def _extract_docx(content: bytes) -> str:
    from docx import Document

    try:
        document = Document(io.BytesIO(content))
    except Exception:  # untrusted input: BadZipFile, XML errors, missing parts, ...
        logger.warning("DOCX text extraction failed", exc_info=True)
        return ""
    blocks = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            blocks.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(block for block in blocks if block.strip())


_GENERIC_CONTENT_TYPES = {"", "application/octet-stream", "binary/octet-stream"}


def _sniff(content_type: str, content: bytes) -> str:
    """Browsers often upload PDF/DOCX as octet-stream; fall back to magic bytes in that case."""
    normalized = (content_type or "").split(";", 1)[0].strip().lower()
    if normalized not in _GENERIC_CONTENT_TYPES:
        return normalized
    if content.startswith(b"%PDF-"):
        return "application/pdf"
    if content.startswith(b"PK\x03\x04") and b"word/" in content[:65536]:
        return next(iter(DOCX_CONTENT_TYPES))
    return normalized


class LibraryTextExtractor:
    """Plain text, PDF text layer (pypdf), and DOCX (python-docx); anything else is a no-op."""

    def extract(self, *, content_type: str, content: bytes) -> str:
        content_type = _sniff(content_type, content)
        if content_type in TEXT_CONTENT_TYPES:
            text = content.decode("utf-8", errors="replace")
        elif content_type in PDF_CONTENT_TYPES:
            text = _extract_pdf(content)
        elif content_type in DOCX_CONTENT_TYPES:
            text = _extract_docx(content)
        else:
            return ""
        text = text.replace("\x00", "")  # NUL bytes are rejected by Postgres text columns
        return text[:MAX_EXTRACTED_CHARS]


# Backwards-compatible name for existing imports.
PlainTextExtractor = LibraryTextExtractor


def get_text_extractor() -> TextExtractor:
    return LibraryTextExtractor()
