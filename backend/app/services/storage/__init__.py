from functools import lru_cache

from app.core.config import get_settings
from app.services.storage.base import StorageBackend
from app.services.storage.local import LocalStorageBackend


@lru_cache(maxsize=1)
def get_storage_backend() -> StorageBackend:
    """Factory returning configured StorageBackend implementation."""
    settings = get_settings()
    if settings.storage_backend == "local":
        return LocalStorageBackend(settings.local_storage_path)
    raise ValueError(f"Unsupported storage backend: {settings.storage_backend}")
