from abc import ABC, abstractmethod
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO


class StorageError(Exception):
    """Raised when a storage read/write/delete operation fails."""


class StorageBackend(ABC):
    """Abstract persistent object/file storage interface (Local FS -> S3-ready)."""

    @abstractmethod
    def save_bytes(self, key: str, data: bytes) -> str:
        """Persist raw bytes under key and return the stored key."""

    @abstractmethod
    def save_file(self, key: str, source_path: Path) -> str:
        """Persist an existing local file under key and return the stored key."""

    @abstractmethod
    def open_stream(self, key: str, chunk_size: int = 65536) -> Iterator[bytes]:
        """Yield file contents in chunks."""

    @abstractmethod
    def read_bytes(self, key: str) -> bytes:
        """Read full object bytes (use only for small files like thumbnails)."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Return True if key exists in storage."""

    @abstractmethod
    def delete(self, key: str) -> None:
        """Delete a single object if it exists."""

    @abstractmethod
    def delete_prefix(self, prefix: str) -> int:
        """Delete all objects under a key prefix and return deleted count."""

    @abstractmethod
    def get_local_path(self, key: str) -> Path | None:
        """Return a local filesystem path when backed by local disk, else None."""
