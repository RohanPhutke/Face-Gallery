from datetime import datetime
import uuid
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.models.photo import Photo, PhotoProcessingStatus
from app.services.google_drive.schemas import DriveImageFile


class PhotoRepository:
    """Data access methods for Photo entities."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, photo_id: uuid.UUID) -> Photo | None:
        return self.db.get(Photo, photo_id)

    def get_by_gallery_and_id(self, gallery_id: uuid.UUID, photo_id: uuid.UUID) -> Photo | None:
        stmt = select(Photo).where(Photo.gallery_id == gallery_id, Photo.id == photo_id)
        return self.db.scalar(stmt)

    def upsert_discovered_images(self, gallery_id: uuid.UUID, images: list[DriveImageFile]) -> int:
        existing_ids = set(
            self.db.scalars(
                select(Photo.source_file_id).where(Photo.gallery_id == gallery_id)
            ).all()
        )
        inserted = 0
        for item in images:
            if item.file_id in existing_ids:
                continue
            photo = Photo(
                gallery_id=gallery_id,
                source_file_id=item.file_id,
                source_folder_id=item.parent_folder_id,
                original_filename=item.name,
                mime_type=item.mime_type,
                file_size=item.size,
                processing_status=PhotoProcessingStatus.DISCOVERED,
            )
            self.db.add(photo)
            existing_ids.add(item.file_id)
            inserted += 1
        self.db.commit()
        return inserted

    def list_by_status(
        self,
        gallery_id: uuid.UUID,
        statuses: tuple[PhotoProcessingStatus, ...],
    ) -> list[Photo]:
        stmt = (
            select(Photo)
            .where(Photo.gallery_id == gallery_id, Photo.processing_status.in_(statuses))
            .order_by(Photo.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def find_duplicate_by_hash(
        self,
        gallery_id: uuid.UUID,
        content_hash: str,
        exclude_photo_id: uuid.UUID,
    ) -> Photo | None:
        stmt = select(Photo).where(
            Photo.gallery_id == gallery_id,
            Photo.content_hash == content_hash,
            Photo.id != exclude_photo_id,
            Photo.storage_key.is_not(None),
        )
        return self.db.scalar(stmt)

    def mark_downloaded(
        self,
        photo: Photo,
        *,
        storage_key: str,
        thumbnail_key: str,
        content_hash: str,
        file_size: int,
        width: int,
        height: int,
        taken_at: datetime | None,
    ) -> Photo:
        photo.storage_key = storage_key
        photo.thumbnail_key = thumbnail_key
        photo.content_hash = content_hash
        photo.file_size = file_size
        photo.width = width
        photo.height = height
        photo.taken_at = taken_at
        photo.processing_status = PhotoProcessingStatus.DOWNLOADED
        photo.error_message = None
        self.db.commit()
        self.db.refresh(photo)
        return photo

    def mark_imported(self, photo: Photo, immich_asset_id: str) -> Photo:
        photo.immich_asset_id = immich_asset_id
        photo.processing_status = PhotoProcessingStatus.IMPORTED
        photo.error_message = None
        self.db.commit()
        self.db.refresh(photo)
        return photo

    def mark_processed(self, photo: Photo) -> Photo:
        photo.processing_status = PhotoProcessingStatus.PROCESSED
        photo.error_message = None
        self.db.commit()
        self.db.refresh(photo)
        return photo

    def mark_failed(self, photo: Photo, error_message: str) -> Photo:
        photo.processing_status = PhotoProcessingStatus.FAILED
        photo.error_message = error_message[:1000]
        photo.retry_count += 1
        self.db.commit()
        self.db.refresh(photo)
        return photo

    def reset_failed_for_retry(self, gallery_id: uuid.UUID) -> int:
        failed_photos = self.list_by_status(gallery_id, (PhotoProcessingStatus.FAILED,))
        for photo in failed_photos:
            photo.error_message = None
            if photo.immich_asset_id:
                photo.processing_status = PhotoProcessingStatus.IMPORTED
            elif photo.storage_key:
                photo.processing_status = PhotoProcessingStatus.DOWNLOADED
            else:
                photo.processing_status = PhotoProcessingStatus.DISCOVERED
        self.db.commit()
        return len(failed_photos)

    def list_gallery_photos(self, gallery_id: uuid.UUID, limit: int = 48, offset: int = 0) -> list[Photo]:
        stmt = (
            select(Photo)
            .where(
                Photo.gallery_id == gallery_id,
                Photo.storage_key.is_not(None),
                Photo.processing_status != PhotoProcessingStatus.FAILED,
            )
            .order_by(
                func.coalesce(Photo.taken_at, Photo.created_at).asc(),
                Photo.original_filename.asc(),
            )
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt).all())

    def count_gallery_photos(self, gallery_id: uuid.UUID) -> int:
        stmt = select(func.count(Photo.id)).where(
            Photo.gallery_id == gallery_id,
            Photo.storage_key.is_not(None),
            Photo.processing_status != PhotoProcessingStatus.FAILED,
        )
        return int(self.db.scalar(stmt) or 0)

    def list_all_for_gallery(self, gallery_id: uuid.UUID) -> list[Photo]:
        stmt = select(Photo).where(Photo.gallery_id == gallery_id)
        return list(self.db.scalars(stmt).all())
