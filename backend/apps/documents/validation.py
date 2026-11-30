"""Upload gatekeeping that runs before any bytes reach storage, scanning or extraction.

Browsers report unreliable content types (often `application/octet-stream`), so the allowlist is
keyed on the file extension, plus a magic-byte check that rejects executables renamed to an
allowed extension. HTML, SVG and script files are deliberately excluded: even though downloads are
always served as attachments with `nosniff`, they have no place in a legal document store.
"""

from pathlib import PurePosixPath

from django.conf import settings
from django.core.exceptions import ValidationError

ALLOWED_EXTENSIONS = frozenset(
    {
        # Text and office documents
        "txt", "md", "csv", "rtf", "pdf",
        "doc", "docx", "odt", "xls", "xlsx", "ods", "ppt", "pptx", "odp",
        # Email exports
        "eml", "msg",
        # Images (scans, photos of evidence)
        "png", "jpg", "jpeg", "gif", "webp", "tif", "tiff", "heic",
    }
)  # fmt: skip

# Windows PE, ELF, Mach-O (both byte orders + fat), and shebang scripts.
_EXECUTABLE_SIGNATURES = (
    b"MZ",
    b"\x7fELF",
    b"\xfe\xed\xfa\xce",
    b"\xfe\xed\xfa\xcf",
    b"\xce\xfa\xed\xfe",
    b"\xcf\xfa\xed\xfe",
    b"\xca\xfe\xba\xbe",
    b"#!",
)


def max_upload_bytes() -> int:
    return int(getattr(settings, "DOCUMENT_MAX_UPLOAD_MB", 25)) * 1024 * 1024


def validate_upload(*, filename: str, size: int, head: bytes) -> None:
    """Raises ValidationError with a user-facing message; `head` is the first bytes of the file."""
    if size <= 0:
        raise ValidationError("The file is empty.")
    limit = max_upload_bytes()
    if size > limit:
        raise ValidationError(f"The file is larger than the {limit // (1024 * 1024)} MB limit.")
    extension = PurePosixPath(filename.replace("\\", "/")).suffix.lower().lstrip(".")
    if extension not in ALLOWED_EXTENSIONS:
        raise ValidationError(
            "This file type is not accepted. Upload a document (PDF, Word, text, spreadsheet, "
            "presentation, email) or an image."
        )
    if head.startswith(_EXECUTABLE_SIGNATURES):
        raise ValidationError("Executable files are not accepted.")
