from io import BytesIO
from pathlib import Path
from PIL import Image
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.gallery import GalleryStatus
from app.models.photo import PhotoProcessingStatus
from app.repositories.gallery_repository import GalleryRepository
from app.repositories.person_repository import PersonRepository
from app.repositories.photo_repository import PhotoRepository
from app.repositories.user_repository import UserRepository
from app.services.google_drive.schemas import DriveImageFile
from app.services.immich.processing_service import ImmichProcessingService
from app.services.immich.schemas import ImmichFace
from app.services.people.sync_service import PeopleSyncService
from app.services.photo.ingestion_service import IngestionService
from app.services.storage.local import LocalStorageBackend
from tests.test_immich_and_people_sync import FakeImmichClient
from tests.test_ingestion_service import FakeDriveClient


def _jpeg_bytes(color: tuple[int, int, int]) -> bytes:
    img = Image.new("RGB", (160, 160), color=color)
    buf = BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_pipeline_resumes_idempotently_after_worker_restart(db_session: Session, tmp_path: Path) -> None:
    """Simulate a worker crash mid-download/import and verify recovery without duplicates."""
    user = UserRepository(db_session).create(email="resume@example.com", password_hash="hash")
    gallery_repo = GalleryRepository(db_session)
    photo_repo = PhotoRepository(db_session)
    person_repo = PersonRepository(db_session)
    storage = LocalStorageBackend(tmp_path / "storage")
    settings = Settings(
        google_drive_download_concurrency=2,
        immich_poll_interval_seconds=0,
        immich_processing_timeout_seconds=30,
    )

    gallery = gallery_repo.create(
        owner_id=user.id,
        public_token="resume-token-1",
        source_folder_url="https://drive.google.com/drive/folders/folderResume123",
        source_folder_id="folderResume123",
    )

    images = [
        DriveImageFile("f1", "folderResume123", "p1.jpg", "image/jpeg"),
        DriveImageFile("f2", "folderResume123", "p2.jpg", "image/jpeg"),
    ]
    payloads = {
        "f1": _jpeg_bytes((200, 100, 50)),
        "f2": _jpeg_bytes((50, 100, 200)),
    }
    drive = FakeDriveClient(images, payloads)
    immich = FakeImmichClient()

    ingestion = IngestionService(gallery_repo, photo_repo, drive, storage, settings)
    proc = ImmichProcessingService(gallery_repo, photo_repo, immich, storage, settings)
    sync = PeopleSyncService(gallery_repo, photo_repo, person_repo, immich, storage)

    # Phase A: Scan completes, only photo 1 downloads & imports before simulated restart
    ingestion.scan_gallery(gallery.id)
    photos = photo_repo.list_all_for_gallery(gallery.id)
    p1 = next(p for p in photos if p.source_file_id == "f1")
    k1 = f"galleries/{gallery.id}/originals/{p1.id}.jpg"
    t1 = f"galleries/{gallery.id}/thumbnails/{p1.id}.jpg"
    storage.save_bytes(k1, payloads["f1"])
    storage.save_bytes(t1, payloads["f1"])
    photo_repo.mark_downloaded(
        p1,
        storage_key=k1,
        thumbnail_key=t1,
        content_hash="h1",
        file_size=len(payloads["f1"]),
        width=160,
        height=160,
        taken_at=None,
    )
    photo_repo.mark_imported(p1, "asset-pre-restart")
    gallery_repo.update_status(gallery, GalleryStatus.IMPORTING, immich_album_id="alb-existing")

    # Phase B: Restarted worker resumes remaining photo f2 without duplicating f1
    ingestion.download_gallery_photos(gallery.id)
    proc.import_gallery_photos(gallery.id)

    refreshed_photos = photo_repo.list_all_for_gallery(gallery.id)
    assert len(refreshed_photos) == 2
    p1_after = next(p for p in refreshed_photos if p.source_file_id == "f1")
    p2_after = next(p for p in refreshed_photos if p.source_file_id == "f2")
    assert p1_after.immich_asset_id == "asset-pre-restart"
    assert p2_after.immich_asset_id is not None and p2_after.immich_asset_id != "asset-pre-restart"

    immich.faces_by_asset[p1_after.immich_asset_id] = [
        ImmichFace("face-1", "person-a", 10, 10, 80, 80, 160, 160),
    ]
    immich.faces_by_asset[p2_after.immich_asset_id] = [
        ImmichFace("face-2", "person-a", 15, 15, 85, 85, 160, 160),
    ]

    proc.wait_for_face_processing(gallery.id)
    ready = sync.sync_gallery_people(gallery.id)
    assert ready.status == GalleryStatus.READY
    assert ready.processed_files == 2

    people = person_repo.list_by_gallery(gallery.id)
    assert len(people) == 1
    assert people[0].photo_count == 2
    assert photo_repo.get_by_id(p1_after.id).processing_status == PhotoProcessingStatus.PROCESSED
