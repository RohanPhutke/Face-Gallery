from pathlib import Path
import pytest

from app.services.storage.base import StorageError
from app.services.storage.local import LocalStorageBackend


def test_local_storage_save_stream_and_delete(tmp_path: Path) -> None:
    storage = LocalStorageBackend(tmp_path)
    storage.save_bytes("galleries/g1/thumbnails/p1.jpg", b"hello-thumb")

    assert storage.exists("galleries/g1/thumbnails/p1.jpg")
    assert storage.read_bytes("galleries/g1/thumbnails/p1.jpg") == b"hello-thumb"
    assert b"".join(storage.open_stream("galleries/g1/thumbnails/p1.jpg", chunk_size=4)) == b"hello-thumb"

    deleted = storage.delete_prefix("galleries/g1")
    assert deleted == 1
    assert not storage.exists("galleries/g1/thumbnails/p1.jpg")


def test_local_storage_blocks_path_traversal(tmp_path: Path) -> None:
    storage = LocalStorageBackend(tmp_path)
    with pytest.raises(StorageError):
        storage.save_bytes("../../outside.txt", b"nope")
