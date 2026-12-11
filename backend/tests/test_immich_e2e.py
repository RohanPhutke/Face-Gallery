import os
from io import BytesIO
from pathlib import Path
from PIL import Image
import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.gallery import GalleryStatus
from app.repositories.gallery_repository import GalleryRepository
from app.repositories.person_repository import PersonRepository
from app.repositories.photo_repository import PhotoRepository
from app.repositories.user_repository import UserRepository
from app.services.google_drive.schemas import DriveImageFile
from app.services.immich.client import HttpxImmichClient
from app.services.immich.processing_service import ImmichProcessingService
from app.services.people.sync_service import PeopleSyncService
from app.services.storage.local import LocalStorageBackend


@pytest.mark.skipif(
    os.getenv("RUN_IMMICH_E2E") != "1",
    reason="Live Immich E2E test skipped unless RUN_IMMICH_E2E=1 is set.",
)
def test_live_immich_upload_processing_and_cleanup(db_session: Session, tmp_path: Path) -> None:
    """Runs against a real Immich instance (requires IMMICH_BASE_URL and IMMICH_API_KEY)."""
    base_url = os.environ["IMMICH_BASE_URL"]
    api_key = os.environ["IMMICH_API_KEY"]

    immich = HttpxImmichClient(base_url=base_url, api_key=api_key, timeout_seconds=30.0)
    assert immich.ping() is True

    user = UserRepository(db_session).create(email="e2e@example.com", password_hash="hash")
    gallery_repo = GalleryRepository(db_session)
    photo_repo = PhotoRepository(db_session)
    person_repo = PersonRepository(db_session)
    storage = LocalStorageBackend(tmp_path / "storage")
    settings = Settings(
        immich_base_url=base_url,
        immich_api_key=api_key,
        immich_poll_interval_seconds=2,
        immich_processing_timeout_seconds=120,
    )

    gallery = gallery_repo.create(
        owner_id=user.id,
        public_token="e2e-live-token",
        source_folder_url="https://drive.google.com/drive/folders/e2eFolder123456",
        source_folder_id="e2eFolder123456",
        title="E2E Live Test",
    )
    photo_repo.upsert_discovered_images(
        gallery.id,
        [DriveImageFile("e2e-f1", "e2eFolder123456", "e2e_sample.jpg", "image/jpeg")],
    )
    photo = photo_repo.list_all_for_gallery(gallery.id)[0]

    img = Image.new("RGB", (256, 256), color=(90, 140, 200))
    buf = BytesIO()
    img.save(buf, format="JPEG")
    raw = buf.getvalue()

    okey = f"galleries/{gallery.id}/originals/{photo.id}.jpg"
    tkey = f"galleries/{gallery.id}/thumbnails/{photo.id}.jpg"
    storage.save_bytes(okey, raw)
    storage.save_bytes(tkey, raw)
    photo_repo.mark_downloaded(
        photo,
        storage_key=okey,
        thumbnail_key=tkey,
        content_hash="e2e-hash",
        file_size=len(raw),
        width=256,
        height=256,
        taken_at=None,
    )

    proc = ImmichProcessingService(gallery_repo, photo_repo, immich, storage, settings)
    sync = PeopleSyncService(gallery_repo, photo_repo, person_repo, immich, storage)

    try:
        proc.import_gallery_photos(gallery.id)
        proc.wait_for_face_processing(gallery.id)
        ready = sync.sync_gallery_people(gallery.id)
        assert ready.status == GalleryStatus.READY
        assert ready.processed_files == 1
    finally:
        refreshed = gallery_repo.get_by_id(gallery.id)
        updated_photo = photo_repo.get_by_id(photo.id)
        if refreshed and refreshed.immich_album_id:
            immich.delete_album(refreshed.immich_album_id)
        if updated_photo and updated_photo.immich_asset_id:
            immich.delete_assets([updated_photo.immich_asset_id], force=True)
