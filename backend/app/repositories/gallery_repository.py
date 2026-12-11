import uuid
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.gallery import Gallery, GalleryStatus
from app.models.photo import Photo, PhotoProcessingStatus


class GalleryRepository:
    """Data access methods for Gallery entities."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, gallery_id: uuid.UUID) -> Gallery | None:
        return self.db.get(Gallery, gallery_id)

    def get_by_public_token(self, public_token: str) -> Gallery | None:
        stmt = select(Gallery).where(
            Gallery.public_token == public_token,
            Gallery.status != GalleryStatus.DELETED,
        )
        return self.db.scalar(stmt)

    def list_by_owner(self, owner_id: uuid.UUID, limit: int = 50, offset: int = 0) -> list[Gallery]:
        stmt = (
            select(Gallery)
            .where(Gallery.owner_id == owner_id, Gallery.status != GalleryStatus.DELETED)
            .order_by(Gallery.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt).all())

    def count_by_owner(self, owner_id: uuid.UUID) -> int:
        stmt = select(func.count(Gallery.id)).where(
            Gallery.owner_id == owner_id,
            Gallery.status != GalleryStatus.DELETED,
        )
        return int(self.db.scalar(stmt) or 0)

    def create(
        self,
        *,
        owner_id: uuid.UUID,
        public_token: str,
        source_folder_url: str,
        source_folder_id: str,
        source_resource_key: str | None = None,
        title: str | None = None,
    ) -> Gallery:
        gallery = Gallery(
            owner_id=owner_id,
            public_token=public_token,
            source_folder_url=source_folder_url,
            source_folder_id=source_folder_id,
            source_resource_key=source_resource_key,
            title=title,
            status=GalleryStatus.CREATED,
        )
        self.db.add(gallery)
        self.db.commit()
        self.db.refresh(gallery)
        return gallery

    def update_status(
        self,
        gallery: Gallery,
        status: GalleryStatus,
        *,
        error_message: str | None = None,
        title: str | None = None,
        total_files: int | None = None,
        immich_album_id: str | None = None,
    ) -> Gallery:
        gallery.status = status
        gallery.error_message = error_message
        if title is not None and not gallery.title:
            gallery.title = title
        if total_files is not None:
            gallery.total_files = total_files
        if immich_album_id is not None:
            gallery.immich_album_id = immich_album_id
        self.db.commit()
        self.db.refresh(gallery)
        return gallery

    def refresh_counters(self, gallery_id: uuid.UUID) -> Gallery | None:
        gallery = self.get_by_id(gallery_id)
        if gallery is None:
            return None

        rows = self.db.execute(
            select(Photo.processing_status, func.count(Photo.id))
            .where(Photo.gallery_id == gallery_id)
            .group_by(Photo.processing_status)
        ).all()
        counts = {status_val: int(cnt) for status_val, cnt in rows}

        total = sum(counts.values())
        downloaded = (
            counts.get(PhotoProcessingStatus.DOWNLOADED, 0)
            + counts.get(PhotoProcessingStatus.IMPORTED, 0)
            + counts.get(PhotoProcessingStatus.PROCESSED, 0)
        )
        imported = (
            counts.get(PhotoProcessingStatus.IMPORTED, 0)
            + counts.get(PhotoProcessingStatus.PROCESSED, 0)
        )
        processed = counts.get(PhotoProcessingStatus.PROCESSED, 0)
        failed = counts.get(PhotoProcessingStatus.FAILED, 0)

        gallery.total_files = total
        gallery.downloaded_files = downloaded
        gallery.imported_files = imported
        gallery.processed_files = processed
        gallery.failed_files = failed
        self.db.commit()
        self.db.refresh(gallery)
        return gallery
