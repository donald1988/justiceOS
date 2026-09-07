"""Text extraction provider abstraction.

No OCR/PDF/DOCX library is wired yet (that remains blocked on an OCR vendor decision per
docs/rag-production-plan.md) — only UTF-8 plain-text content types are supported for now.
Anything else extracts to an empty string, which simply means that document never gets any
`SearchChunk` rows (visible via `DocumentVersion.extracted_text` staying empty), not an error.
"""

from typing import Protocol

TEXT_CONTENT_TYPES = {"text/plain", "text/markdown", "text/csv"}


class TextExtractor(Protocol):
    def extract(self, *, content_type: str, content: bytes) -> str: ...


class PlainTextExtractor:
    """Handles UTF-8 text content types directly; everything else is a documented no-op."""

    def extract(self, *, content_type: str, content: bytes) -> str:
        if content_type not in TEXT_CONTENT_TYPES:
            return ""
        return content.decode("utf-8", errors="replace")


def get_text_extractor() -> TextExtractor:
    return PlainTextExtractor()
