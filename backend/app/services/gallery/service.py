from collections.abc import Callable
import uuid

from app.core.exceptions import AppError, AuthorizationError, NotFoundError
from app.core.security import generate_public_token
from app.models.gallery import Gallery, GalleryStatus
from app.models.person import Person
from app.models.photo import Photo, PhotoProcessingStatus
from app.models.user import User
from app.repositories.gallery_repository import GalleryRepository
from app.repositories.person_repository import PersonRepository
from app.repositories.photo_repository import PhotoRepository
from app.services.google_drive.client import GoogleDriveClient
from app.services.google_drive.exceptions import (
    DriveAccessDeniedError,
    DriveError,
    DriveFolderNotFoundError,
    DriveInvalidUrlError,
)
from app.services.google_drive.url_parser import parse_drive_folder_url


class GalleryService:
    """Business logic for creator gallery management and public gallery queries."""

    def __init__(
        self,
        gallery_repo: GalleryRepository,
        photo_repo: PhotoRepository,
        person_repo: PersonRepository,
        drive_client: GoogleDriveClient | None = None,
        enqueue_pipeline: Callable[[str], None] | None = None,
        enqueue_cleanup: Callable[[str, str | None, list[str]], None] | None = None,
    ) -> None:
        self.gallery_repo = gallery_repo
        self.photo_repo = photo_repo
        self.person_repo = person_repo
        self.drive_client = drive_client
        self.enqueue_pipeline = enqueue_pipeline
        self.enqueue_cleanup = enqueue_cleanup

    def create_gallery(self, owner: User, source_folder_url: str, title: str | None = None) -> Gallery:
        try:
            folder_ref = parse_drive_folder_url(source_folder_url)
        except DriveInvalidUrlError as exc:
            raise AppError(str(exc), status_code=400, code="invalid_drive_url") from exc

        resolved_title = title.strip() if title and title.strip() else None
        if self.drive_client is not None:
            try:
                folder_info = self.drive_client.verify_folder_accessible(folder_ref)
                if not resolved_title:
                    resolved_title = folder_info.name
            except DriveAccessDeniedError as exc:
                raise AppError(str(exc), status_code=403, code="drive_access_denied") from exc
            except DriveFolderNotFoundError as exc:
                raise AppError(str(exc), status_code=404, code="drive_folder_not_found") from exc
            except DriveError as exc:
                raise AppError(str(exc), status_code=502, code="drive_error") from exc

        gallery = self.gallery_repo.create(
            owner_id=owner.id,
            public_token=generate_public_token(),
            source_folder_url=source_folder_url.strip(),
            source_folder_id=folder_ref.folder_id,
            source_resource_key=folder_ref.resource_key,
            title=resolved_title,
        )

        if self.enqueue_pipeline is not None:
            self.enqueue_pipeline(str(gallery.id))

        return gallery

    def list_owner_galleries(self, owner: User, limit: int, offset: int) -> tuple[list[Gallery], int]:
        items = self.gallery_repo.list_by_owner(owner.id, limit=limit, offset=offset)
        total = self.gallery_repo.count_by_owner(owner.id)
        return items, total

    def get_owned_gallery(self, owner: User, gallery_id: uuid.UUID) -> Gallery:
        gallery = self.gallery_repo.get_by_id(gallery_id)
        if gallery is None or gallery.status == GalleryStatus.DELETED:
            raise NotFoundError("Gallery not found.")
        if gallery.owner_id != owner.id:
            raise AuthorizationError("You do not have permission to manage this gallery.")
        return gallery

    def retry_gallery(self, owner: User, gallery_id: uuid.UUID) -> Gallery:
        gallery = self.get_owned_gallery(owner, gallery_id)
        self.photo_repo.reset_failed_for_retry(gallery.id)
        refreshed = self.gallery_repo.refresh_counters(gallery.id)
        assert refreshed is not None

        next_status = GalleryStatus.CREATED if refreshed.total_files == 0 else GalleryStatus.DOWNLOADING
        updated = self.gallery_repo.update_status(refreshed, next_status, error_message=None)

        if self.enqueue_pipeline is not None:
            self.enqueue_pipeline(str(updated.id))
        return updated

    def delete_gallery(self, owner: User, gallery_id: uuid.UUID) -> None:
        gallery = self.get_owned_gallery(owner, gallery_id)
        photos = self.photo_repo.list_all_for_gallery(gallery.id)
        asset_ids = [p.immich_asset_id for p in photos if p.immich_asset_id]
        album_id = gallery.immich_album_id
        gid_str = str(gallery.id)

        self.gallery_repo.db.delete(gallery)
        self.gallery_repo.db.commit()

        if self.enqueue_cleanup is not None:
            self.enqueue_cleanup(gid_str, album_id, asset_ids)

    def get_public_gallery(self, public_token: str) -> Gallery:
        gallery = self.gallery_repo.get_by_public_token(public_token)
        if gallery is None:
            raise NotFoundError("Gallery not found.")
        return gallery

    def get_recent_photo_errors(self, gallery_id: uuid.UUID, limit: int = 10) -> list[Photo]:
        failed = self.photo_repo.list_by_status(gallery_id, (PhotoProcessingStatus.FAILED,))
        return [p for p in failed[:limit] if p.error_message]

    def get_public_person(self, gallery_id: uuid.UUID, person_id: uuid.UUID) -> Person:
        person = self.person_repo.get_by_gallery_and_id(gallery_id, person_id)
        if person is None:
            raise NotFoundError("Person not found in this gallery.")
        return person

    def get_public_photo(self, gallery_id: uuid.UUID, photo_id: uuid.UUID) -> Photo:
        photo = self.photo_repo.get_by_gallery_and_id(gallery_id, photo_id)
        if photo is None:
            raise NotFoundError("Photograph not found in this gallery.")
        return photo
