from datetime import datetime, timezone
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.routes.galleries import get_creator_gallery_service
from app.models.gallery import GalleryStatus
from app.models.photo import PhotoProcessingStatus
from app.repositories.gallery_repository import GalleryRepository
from app.repositories.person_repository import PersonRepository
from app.repositories.photo_repository import PhotoRepository
from app.services.gallery.service import GalleryService
from app.services.google_drive.client import GoogleDriveClient
from app.services.google_drive.exceptions import DriveAccessDeniedError
from app.services.google_drive.schemas import DriveFolderInfo, DriveFolderRef, DriveImageFile, DriveScanResult
from app.services.storage import get_storage_backend
from app.services.storage.local import LocalStorageBackend


class _StubDriveClient(GoogleDriveClient):
    def __init__(self, deny: bool = False) -> None:
        self.deny = deny

    def verify_folder_accessible(self, folder_ref: DriveFolderRef) -> DriveFolderInfo:
        if self.deny:
            raise DriveAccessDeniedError("Folder is private.")
        return DriveFolderInfo(folder_id=folder_ref.folder_id, name="Summer Wedding")

    def scan_folder_recursive(self, folder_ref: DriveFolderRef) -> DriveScanResult:
        raise NotImplementedError

    def download_file(self, file_id: str, dest_path: Path, max_bytes: int, resource_key: str | None = None):
        raise NotImplementedError


def _register_and_get_token(client: TestClient, email: str) -> str:
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": "secure-password-123"},
    )
    assert resp.status_code == 201
    return resp.json()["access_token"]


def test_gallery_creation_requires_jwt_and_validates_drive_url(client: TestClient, db_session: Session) -> None:
    dispatched: list[str] = []
    client.app.dependency_overrides[get_creator_gallery_service] = lambda: GalleryService(
        gallery_repo=GalleryRepository(db_session),
        photo_repo=PhotoRepository(db_session),
        person_repo=PersonRepository(db_session),
        drive_client=_StubDriveClient(),
        enqueue_pipeline=dispatched.append,
    )

    # Unauthenticated creation blocked
    unauth = client.post(
        "/api/galleries",
        json={"source_folder_url": "https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQr"},
    )
    assert unauth.status_code == 401

    token = _register_and_get_token(client, "alice@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Invalid URL rejected
    bad_url = client.post(
        "/api/galleries",
        headers=headers,
        json={"source_folder_url": "https://evil.example.com/drive/folders/1AbCdEfGhIjKlMnOpQr"},
    )
    assert bad_url.status_code == 400

    # Valid URL succeeds
    created = client.post(
        "/api/galleries",
        headers=headers,
        json={"source_folder_url": "https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQr"},
    )
    assert created.status_code == 201
    body = created.json()
    assert body["title"] == "Summer Wedding"
    assert body["status"] == "CREATED"
    assert len(dispatched) == 1


def test_private_drive_folder_returns_403(client: TestClient, db_session: Session) -> None:
    client.app.dependency_overrides[get_creator_gallery_service] = lambda: GalleryService(
        gallery_repo=GalleryRepository(db_session),
        photo_repo=PhotoRepository(db_session),
        person_repo=PersonRepository(db_session),
        drive_client=_StubDriveClient(deny=True),
    )
    token = _register_and_get_token(client, "bob@example.com")
    resp = client.post(
        "/api/galleries",
        headers={"Authorization": f"Bearer {token}"},
        json={"source_folder_url": "https://drive.google.com/drive/folders/1PrivateFolderId123"},
    )
    assert resp.status_code == 403


def test_public_gallery_browsing_downloads_isolation_and_owner_deletion(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
) -> None:
    storage = LocalStorageBackend(tmp_path / "storage")
    cleanup_calls: list[tuple[str, str | None, list[str]]] = []

    client.app.dependency_overrides[get_storage_backend] = lambda: storage
    client.app.dependency_overrides[get_creator_gallery_service] = lambda: GalleryService(
        gallery_repo=GalleryRepository(db_session),
        photo_repo=PhotoRepository(db_session),
        person_repo=PersonRepository(db_session),
        drive_client=_StubDriveClient(),
        enqueue_pipeline=lambda _gid: None,
        enqueue_cleanup=lambda gid, alb, assets: cleanup_calls.append((gid, alb, assets)),
    )

    owner_token = _register_and_get_token(client, "owner@example.com")
    other_token = _register_and_get_token(client, "other@example.com")

    g1_resp = client.post(
        "/api/galleries",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"source_folder_url": "https://drive.google.com/drive/folders/1GalleryOneFolder123"},
    ).json()
    g2_resp = client.post(
        "/api/galleries",
        headers={"Authorization": f"Bearer {other_token}"},
        json={"source_folder_url": "https://drive.google.com/drive/folders/1GalleryTwoFolder123"},
    ).json()

    gallery_repo = GalleryRepository(db_session)
    photo_repo = PhotoRepository(db_session)
    person_repo = PersonRepository(db_session)

    g1 = gallery_repo.get_by_public_token(g1_resp["public_token"])
    g2 = gallery_repo.get_by_public_token(g2_resp["public_token"])
    assert g1 is not None and g2 is not None

    photo_repo.upsert_discovered_images(
        g1.id,
        [
            DriveImageFile("d1", "f1", "ceremony_01.jpg", "image/jpeg"),
            DriveImageFile("d2", "f1", "venue_wide.jpg", "image/jpeg"),
        ],
    )
    photo_repo.upsert_discovered_images(
        g2.id,
        [DriveImageFile("d3", "f2", "other_secret.jpg", "image/jpeg")],
    )

    g1_photos = photo_repo.list_all_for_gallery(g1.id)
    g2_photos = photo_repo.list_all_for_gallery(g2.id)

    for idx, photo in enumerate(g1_photos):
        okey = f"galleries/{g1.id}/originals/{photo.id}.jpg"
        tkey = f"galleries/{g1.id}/thumbnails/{photo.id}.jpg"
        storage.save_bytes(okey, f"original-bytes-{photo.original_filename}".encode())
        storage.save_bytes(tkey, b"thumb-bytes")
        photo_repo.mark_downloaded(
            photo,
            storage_key=okey,
            thumbnail_key=tkey,
            content_hash=f"h-{photo.id}",
            file_size=len(f"original-bytes-{photo.original_filename}"),
            width=800,
            height=600,
            taken_at=datetime(2026, 5, 1, 12, idx, tzinfo=timezone.utc),
        )
        photo_repo.mark_imported(photo, f"immich-{photo.id}")
        photo_repo.mark_processed(photo)

    # Person in g1 appears only in ceremony_01.jpg
    p_thumb = f"galleries/{g1.id}/people/imp-1.jpg"
    storage.save_bytes(p_thumb, b"person-thumb")
    created_people = person_repo.replace_gallery_people(g1.id, {"imp-1": (p_thumb, {g1_photos[0].id})})
    gallery_repo.refresh_counters(g1.id)
    gallery_repo.update_status(g1, GalleryStatus.READY, immich_album_id="alb-g1")

    # Public access WITHOUT Authorization header works
    pub = client.get(f"/api/galleries/{g1.public_token}")
    assert pub.status_code == 200
    assert pub.json()["status"] == "READY"
    assert pub.json()["people_count"] == 1

    people_res = client.get(f"/api/galleries/{g1.public_token}/people")
    assert people_res.status_code == 200
    assert people_res.json()["total"] == 1
    person_id = people_res.json()["items"][0]["id"]

    # Person thumbnail & photos
    assert client.get(f"/api/galleries/{g1.public_token}/people/{person_id}/thumbnail").content == b"person-thumb"
    person_photos = client.get(f"/api/galleries/{g1.public_token}/people/{person_id}/photos").json()
    assert person_photos["total"] == 1
    assert person_photos["items"][0]["original_filename"] == "ceremony_01.jpg"

    # All Photos includes photo without faces (venue_wide.jpg)
    all_photos = client.get(f"/api/galleries/{g1.public_token}/photos").json()
    assert all_photos["total"] == 2

    # Download original preserves filename
    dl = client.get(f"/api/galleries/{g1.public_token}/photos/{g1_photos[0].id}/original?download=1")
    assert dl.status_code == 200
    assert dl.content == b"original-bytes-ceremony_01.jpg"
    assert "attachment" in dl.headers["content-disposition"]
    assert "ceremony_01.jpg" in dl.headers["content-disposition"]

    # Cross-gallery asset access blocked (g2's photo cannot be accessed via g1's public_token)
    cross = client.get(f"/api/galleries/{g1.public_token}/photos/{g2_photos[0].id}/original")
    assert cross.status_code == 404

    # Unauthorized deletion by other user returns 403
    unauth_del = client.delete(
        f"/api/galleries/{g1.id}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert unauth_del.status_code == 403

    # Owner deletion succeeds & schedules cleanup
    ok_del = client.delete(
        f"/api/galleries/{g1.id}",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert ok_del.status_code == 204
    assert len(cleanup_calls) == 1
    assert cleanup_calls[0][1] == "alb-g1"
    assert len(cleanup_calls[0][2]) == 2

    # Deleted gallery is no longer publicly accessible
    assert client.get(f"/api/galleries/{g1.public_token}").status_code == 404
