from datetime import datetime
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
from app.services.immich.client import ImmichClient
from app.services.immich.exceptions import ImmichError, ImmichUploadError
from app.services.immich.processing_service import ImmichProcessingService
from app.services.immich.schemas import ImmichFace, ImmichQueueCounts, ImmichUploadResult
from app.services.people.sync_service import PeopleSyncService
from app.services.storage.local import LocalStorageBackend


def _jpeg_bytes(color: tuple[int, int, int]) -> bytes:
    img = Image.new("RGB", (200, 160), color=color)
    buf = BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


class FakeImmichClient(ImmichClient):
    def __init__(self) -> None:
        self.albums: dict[str, list[str]] = {}
        self.fail_filenames: set[str] = set()
        self.poll_step = 0
        self.faces_by_asset: dict[str, list[ImmichFace]] = {}
        self._counter = 0

    def ping(self) -> bool:
        return True

    def create_album(self, album_name: str, description: str | None = None) -> str:
        album_id = f"alb-{len(self.albums) + 1}"
        self.albums[album_id] = []
        return album_id

    def add_assets_to_album(self, album_id: str, asset_ids: list[str]) -> None:
        self.albums.setdefault(album_id, []).extend(asset_ids)

    def delete_album(self, album_id: str) -> None:
        self.albums.pop(album_id, None)

    def upload_asset(
        self,
        *,
        file_path: Path,
        device_asset_id: str,
        device_id: str,
        file_created_at: datetime,
        file_modified_at: datetime,
        filename: str,
        mime_type: str,
    ) -> ImmichUploadResult:
        if filename in self.fail_filenames:
            raise ImmichUploadError(f"Simulated upload failure for {filename}")
        self._counter += 1
        return ImmichUploadResult(asset_id=f"asset-{self._counter}", status="created")

    def delete_assets(self, asset_ids: list[str], force: bool = True) -> None:
        return None

    def get_job_queues(self) -> dict[str, ImmichQueueCounts]:
        self.poll_step += 1
        if self.poll_step == 1:
            return {
                "faceDetection": ImmichQueueCounts("faceDetection", active=1, waiting=0, delayed=0, failed=0),
                "facialRecognition": ImmichQueueCounts("facialRecognition", active=0, waiting=1, delayed=0, failed=0),
            }
        return {
            "faceDetection": ImmichQueueCounts("faceDetection", active=0, waiting=0, delayed=0, failed=0),
            "facialRecognition": ImmichQueueCounts("facialRecognition", active=0, waiting=0, delayed=0, failed=0),
        }

    def get_asset_faces(self, asset_id: str) -> list[ImmichFace]:
        return self.faces_by_asset.get(asset_id, [])

    def get_person_thumbnail(self, person_id: str) -> bytes | None:
        return _jpeg_bytes((100, 100, 100))


def test_immich_import_processing_and_strict_gallery_isolation(db_session: Session, tmp_path: Path) -> None:
    user = UserRepository(db_session).create(email="creator@example.com", password_hash="hash")
    gallery_repo = GalleryRepository(db_session)
    photo_repo = PhotoRepository(db_session)
    person_repo = PersonRepository(db_session)
    storage = LocalStorageBackend(tmp_path / "storage")
    settings = Settings(immich_poll_interval_seconds=0, immich_processing_timeout_seconds=30)

    g1 = gallery_repo.create(
        owner_id=user.id,
        public_token="gal-a",
        source_folder_url="https://drive.google.com/drive/folders/folderA123456",
        source_folder_id="folderA123456",
        title="Gallery A",
    )
    g2 = gallery_repo.create(
        owner_id=user.id,
        public_token="gal-b",
        source_folder_url="https://drive.google.com/drive/folders/folderB123456",
        source_folder_id="folderB123456",
        title="Gallery B",
    )

    photo_repo.upsert_discovered_images(
        g1.id,
        [
            DriveImageFile("a1", "folderA123456", "group.jpg", "image/jpeg"),
            DriveImageFile("a2", "folderA123456", "landscape.jpg", "image/jpeg"),
            DriveImageFile("a3", "folderA123456", "bad_upload.jpg", "image/jpeg"),
        ],
    )
    photo_repo.upsert_discovered_images(
        g2.id,
        [DriveImageFile("b1", "folderB123456", "other_event.jpg", "image/jpeg")],
    )

    for photo in photo_repo.list_all_for_gallery(g1.id) + photo_repo.list_all_for_gallery(g2.id):
        key = f"galleries/{photo.gallery_id}/originals/{photo.id}.jpg"
        tkey = f"galleries/{photo.gallery_id}/thumbnails/{photo.id}.jpg"
        storage.save_bytes(key, _jpeg_bytes((180, 40, 40) if photo.gallery_id == g1.id else (40, 40, 180)))
        storage.save_bytes(tkey, _jpeg_bytes((120, 120, 120)))
        photo_repo.mark_downloaded(
            photo,
            storage_key=key,
            thumbnail_key=tkey,
            content_hash=f"hash-{photo.id}",
            file_size=1024,
            width=200,
            height=160,
            taken_at=None,
        )

    immich = FakeImmichClient()
    immich.fail_filenames.add("bad_upload.jpg")

    proc = ImmichProcessingService(gallery_repo, photo_repo, immich, storage, settings)
    sync = PeopleSyncService(gallery_repo, photo_repo, person_repo, immich, storage)

    g1_imported = proc.import_gallery_photos(g1.id)
    assert g1_imported.status == GalleryStatus.PROCESSING
    assert g1_imported.imported_files == 2
    assert g1_imported.failed_files == 1

    g2_imported = proc.import_gallery_photos(g2.id)
    assert g2_imported.imported_files == 1

    # Assign faces: notice shared Immich person ID "immich-person-shared" appears in BOTH g1 and g2
    g1_photos = {p.original_filename: p for p in photo_repo.list_all_for_gallery(g1.id)}
    g2_photos = {p.original_filename: p for p in photo_repo.list_all_for_gallery(g2.id)}

    # group.jpg has 2 people; landscape.jpg has 0 faces
    immich.faces_by_asset[g1_photos["group.jpg"].immich_asset_id] = [
        ImmichFace("f1", "immich-person-shared", 20, 20, 80, 80, 200, 160),
        ImmichFace("f2", "immich-person-two", 100, 20, 160, 80, 200, 160),
    ]
    immich.faces_by_asset[g1_photos["landscape.jpg"].immich_asset_id] = []
    immich.faces_by_asset[g2_photos["other_event.jpg"].immich_asset_id] = [
        ImmichFace("f3", "immich-person-shared", 30, 30, 90, 90, 200, 160),
    ]

    proc.wait_for_face_processing(g1.id)
    g1_ready = sync.sync_gallery_people(g1.id)
    g2_ready = sync.sync_gallery_people(g2.id)

    assert g1_ready.status == GalleryStatus.READY
    assert g1_ready.processed_files == 2
    assert g2_ready.status == GalleryStatus.READY

    # Verify strict isolation: Gallery A people ONLY reference Gallery A photos and Gallery A thumbnails
    g1_people = person_repo.list_by_gallery(g1.id)
    g2_people = person_repo.list_by_gallery(g2.id)
    assert len(g1_people) == 2
    assert len(g2_people) == 1

    for person in g1_people:
        assert person.thumbnail_key is not None
        assert str(g1.id) in person.thumbnail_key
        assert storage.exists(person.thumbnail_key)
        linked_photos = person_repo.list_photos_for_person(g1.id, person.id)
        assert [p.id for p in linked_photos] == [g1_photos["group.jpg"].id]

    # Gallery B's person ONLY links to Gallery B's photo (never Gallery A!)
    b_linked = person_repo.list_photos_for_person(g2.id, g2_people[0].id)
    assert [p.id for p in b_linked] == [g2_photos["other_event.jpg"].id]

    # Landscape photo (0 faces) is still PROCESSED and appears in All Photos
    assert photo_repo.get_by_id(g1_photos["landscape.jpg"].id).processing_status == PhotoProcessingStatus.PROCESSED


def test_wait_for_face_processing_survives_transient_immich_restart(db_session: Session, tmp_path: Path) -> None:
    user = UserRepository(db_session).create(email="poll@example.com", password_hash="hash")
    gallery_repo = GalleryRepository(db_session)
    photo_repo = PhotoRepository(db_session)
    storage = LocalStorageBackend(tmp_path / "storage")
    settings = Settings(immich_poll_interval_seconds=0, immich_processing_timeout_seconds=10)

    gallery = gallery_repo.create(
        owner_id=user.id,
        public_token="poll-tok",
        source_folder_url="https://drive.google.com/drive/folders/folderPoll123456",
        source_folder_id="folderPoll123456",
    )

    class _FlakyImmichClient(FakeImmichClient):
        def get_job_queues(self):
            self.poll_step += 1
            if self.poll_step == 1:
                raise ImmichError("Network error contacting Immich: [Errno 111] Connection refused")
            return super().get_job_queues()

    proc = ImmichProcessingService(gallery_repo, photo_repo, _FlakyImmichClient(), storage, settings)
    result = proc.wait_for_face_processing(gallery.id)
    assert result.status == GalleryStatus.PROCESSING
