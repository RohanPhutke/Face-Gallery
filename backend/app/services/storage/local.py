from collections.abc import Iterator
import os
from pathlib import Path
import shutil
import uuid

from app.services.storage.base import StorageBackend, StorageError


class LocalStorageBackend(StorageBackend):
    """Persistent local filesystem storage implementation with path-traversal protection."""

    def __init__(self, root_dir: str | Path) -> None:
        self.root_dir = Path(os.path.abspath(os.fspath(root_dir)))
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_key(self, key: str) -> Path:
        clean_key = key.strip().lstrip("/\\")
        if not clean_key:
            raise StorageError("Storage key must not be empty.")
        candidate = Path(os.path.abspath(os.path.join(os.fspath(self.root_dir), clean_key)))
        try:
            candidate.relative_to(self.root_dir)
        except ValueError as exc:
            raise StorageError(f"Invalid storage key path traversal attempt: {key}") from exc
        return candidate

    def save_bytes(self, key: str, data: bytes) -> str:
        target = self._resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        try:
            tmp_path.write_bytes(data)
            os.replace(tmp_path, target)
        except OSError as exc:
            tmp_path.unlink(missing_ok=True)
            raise StorageError(f"Failed to write storage key '{key}': {exc}") from exc
        return key

    def save_file(self, key: str, source_path: Path) -> str:
        target = self._resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        try:
            shutil.copyfile(source_path, tmp_path)
            os.replace(tmp_path, target)
        except OSError as exc:
            tmp_path.unlink(missing_ok=True)
            raise StorageError(f"Failed to save file to '{key}': {exc}") from exc
        return key

    def open_stream(self, key: str, chunk_size: int = 65536) -> Iterator[bytes]:
        target = self._resolve_key(key)
        if not target.is_file():
            raise StorageError(f"Storage object not found: {key}")

        def _reader() -> Iterator[bytes]:
            with target.open("rb") as fh:
                while chunk := fh.read(chunk_size):
                    yield chunk

        return _reader()

    def read_bytes(self, key: str) -> bytes:
        target = self._resolve_key(key)
        if not target.is_file():
            raise StorageError(f"Storage object not found: {key}")
        return target.read_bytes()

    def exists(self, key: str) -> bool:
        try:
            return self._resolve_key(key).is_file()
        except StorageError:
            return False

    def delete(self, key: str) -> None:
        target = self._resolve_key(key)
        target.unlink(missing_ok=True)

    def delete_prefix(self, prefix: str) -> int:
        target = self._resolve_key(prefix)
        if not target.exists():
            return 0
        if target.is_file():
            target.unlink(missing_ok=True)
            return 1
        count = sum(1 for item in target.rglob("*") if item.is_file())
        shutil.rmtree(target, ignore_errors=True)
        return count

    def get_local_path(self, key: str) -> Path | None:
        target = self._resolve_key(key)
        return target if target.is_file() else None
