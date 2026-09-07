"""Storage provider abstraction; binary content never lives in MySQL."""

from typing import Protocol

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage


class DocumentStorageProvider(Protocol):
    def save(self, *, key: str, content: bytes) -> str: ...

    def delete(self, *, key: str) -> None: ...

    def open(self, *, key: str): ...


class LocalDocumentStorage:
    """Development/test storage adapter; production swaps in object storage."""

    def save(self, *, key: str, content: bytes) -> str:
        return default_storage.save(key, ContentFile(content))

    def delete(self, *, key: str) -> None:
        if default_storage.exists(key):
            default_storage.delete(key)

    def open(self, *, key: str):
        return default_storage.open(key, "rb")


def get_storage_provider() -> DocumentStorageProvider:
    return LocalDocumentStorage()
