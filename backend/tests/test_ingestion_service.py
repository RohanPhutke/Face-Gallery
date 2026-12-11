from io import BytesIO
from pathlib import Path
from PIL import Image
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.gallery import GalleryStatus
from app.models.photo import PhotoProcessingStatus
from app.repositories.gallery_repository import GalleryRepository
from app.repositories.photo_repository import PhotoRepository
from app.repositories.user_repository import UserRepository
from app.services.google_drive.client import GoogleDriveClient
from app.services.google_drive.exceptions import DriveDownloadError
from app.services.google_drive.schemas import DriveFolderInfo, DriveFolderRef, DriveImageFile, DriveScanResult
from app.services.photo.ingestion_service import IngestionService
from app.services.storage.local import LocalStorageBackend


def _make_jpeg_bytes(color: tuple[int, int, int]) -> bytes:
    img = Image.new("RGB", (120, 80), color=color)
    buf = BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


class FakeDriveClient(GoogleDriveClient):
    def __init__(self, images: list[DriveImageFile], payloads: dict[str, bytes | Exception]) -> None:
        self._images = images
        self._payloads = payloads

    def verify_folder_accessible(self, folder_ref: DriveFolderRef) -> DriveFolderInfo:
        return DriveFolderInfo(folder_id=folder_ref.folder_id, name="Test Event")

    def scan_folder_recursive(self, folder_ref: DriveFolderRef) -> DriveScanResult:
        return DriveScanResult(
            folder_info=DriveFolderInfo(folder_id=folder_ref.folder_id, name="Test Event"),
            images=self._images,
            folders_scanned=1,
        )

    def download_file(
        self,
        file_id: str,
        dest_path: Path,
        max_bytes: int,
        resource_key: str | None = None,
    ) -> tuple[str, int]:
        import hashlib

        payload = self._payloads[file_id]
        if isinstance(payload, Exception):
            raise payload
        dest_path.write_bytes(payload)
        return hashlib.sha256(payload).hexdigest(), len(payload)


def test_scan_download_deduplicate_and_retry(db_session: Session, tmp_path: Path) -> None:
    user = UserRepository(db_session).create(email="owner@example.com", password_hash="hash")
    gallery_repo = GalleryRepository(db_session)
    photo_repo = PhotoRepository(db_session)
    gallery = gallery_repo.create(
        owner_id=user.id,
        public_token="pub-tok-123",
        source_folder_url="https://drive.google.com/drive/folders/folder123456",
        source_folder_id="folder123456",
    )

    same_bytes = _make_jpeg_bytes((200, 30, 40))
    images = [
        DriveImageFile(file_id="f1", parent_folder_id="folder123456", name="a.jpg", mime_type="image/jpeg"),
        DriveImageFile(file_id="f2", parent_folder_id="folder123456", name="a_copy.jpg", mime_type="image/jpeg"),
        DriveImageFile(file_id="f3", parent_folder_id="folder123456", name="broken.jpg", mime_type="image/jpeg"),
    ]
    payloads: dict[str, bytes | Exception] = {
        "f1": same_bytes,
        "f2": same_bytes,  # identical content hash -> deduplicated storage
        "f3": DriveDownloadError("interrupted download"),
    }

    storage = LocalStorageBackend(tmp_path / "storage")
    settings = Settings(google_drive_download_concurrency=2)
    service = IngestionService(gallery_repo, photo_repo, FakeDriveClient(images, payloads), storage, settings)

    scanned = service.scan_gallery(gallery.id)
    assert scanned.total_files == 3
    assert scanned.title == "Test Event"

    after_dl = service.download_gallery_photos(gallery.id)
    assert after_dl.status == GalleryStatus.DOWNLOADING
    assert after_dl.downloaded_files == 2
    assert after_dl.failed_files == 1

    photos = photo_repo.list_all_for_gallery(gallery.id)
    by_fid = {p.source_file_id: p for p in photos}
    assert by_fid["f1"].storage_key == by_fid["f2"].storage_key
    assert by_fid["f1"].width == 120 and by_fid["f1"].height == 80
    assert by_fid["f3"].processing_status == PhotoProcessingStatus.FAILED

    # Retry recoverable failure
    payloads["f3"] = _make_jpeg_bytes((20, 120, 220))
    reset_count = photo_repo.reset_failed_for_retry(gallery.id)
    assert reset_count == 1
    after_retry = service.download_gallery_photos(gallery.id)
    assert after_retry.downloaded_files == 3
    assert after_retry.failed_files == 0
