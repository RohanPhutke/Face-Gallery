from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import tempfile
import uuid

from app.core.config import Settings
from app.core.logging import gallery_id_ctx, get_logger
from app.models.gallery import Gallery, GalleryStatus
from app.models.photo import Photo, PhotoProcessingStatus
from app.repositories.gallery_repository import GalleryRepository
from app.repositories.photo_repository import PhotoRepository
from app.services.google_drive.client import GoogleDriveClient, SUPPORTED_IMAGE_MIME_TYPES
from app.services.google_drive.exceptions import DriveError
from app.services.google_drive.schemas import DriveFolderRef
from app.services.photo.image_processor import ImageProcessingError, process_image_file
from app.services.storage.base import StorageBackend, StorageError

logger = get_logger(__name__)


class IngestionService:
    """Coordinates Google Drive folder scanning, photo downloads, thumbnails, and storage."""

    def __init__(
        self,
        gallery_repo: GalleryRepository,
        photo_repo: PhotoRepository,
        drive_client: GoogleDriveClient,
        storage: StorageBackend,
        settings: Settings,
    ) -> None:
        self.gallery_repo = gallery_repo
        self.photo_repo = photo_repo
        self.drive_client = drive_client
        self.storage = storage
        self.settings = settings

    def scan_gallery(self, gallery_id: uuid.UUID) -> Gallery:
        """Traverse the public Google Drive folder and record discovered image files."""
        token = gallery_id_ctx.set(str(gallery_id))
        try:
            gallery = self.gallery_repo.get_by_id(gallery_id)
            if gallery is None or gallery.status == GalleryStatus.DELETED:
                raise ValueError(f"Gallery {gallery_id} not found.")

            self.gallery_repo.update_status(gallery, GalleryStatus.SCANNING, error_message=None)
            folder_ref = DriveFolderRef(
                folder_id=gallery.source_folder_id,
                resource_key=gallery.source_resource_key,
            )
            scan_result = self.drive_client.scan_folder_recursive(folder_ref)

            self.photo_repo.upsert_discovered_images(gallery.id, scan_result.images)
            self.gallery_repo.update_status(
                gallery,
                GalleryStatus.SCANNING,
                title=scan_result.folder_info.name,
            )
            updated = self.gallery_repo.refresh_counters(gallery.id)
            assert updated is not None

            if updated.total_files == 0:
                return self.gallery_repo.update_status(
                    updated,
                    GalleryStatus.FAILED,
                    error_message="No supported image files were found in this Google Drive folder.",
                )

            logger.info(
                "Scanned folder %s: %d images discovered (%d skipped, %d inaccessible)",
                gallery.source_folder_id,
                updated.total_files,
                scan_result.skipped_files,
                scan_result.inaccessible_items,
            )
            return updated
        except DriveError as exc:
            gallery = self.gallery_repo.get_by_id(gallery_id)
            if gallery is not None:
                self.gallery_repo.update_status(gallery, GalleryStatus.FAILED, error_message=str(exc))
            raise
        finally:
            gallery_id_ctx.reset(token)

    def _download_single_photo(
        self,
        gallery_id: uuid.UUID,
        photo_id: uuid.UUID,
        source_file_id: str,
        mime_type: str,
        original_filename: str,
        resource_key: str | None,
    ) -> dict[str, object]:
        """Download, validate, hash, and thumbnail one photo into temporary local disk first."""
        ext = Path(original_filename).suffix.lower() or SUPPORTED_IMAGE_MIME_TYPES.get(mime_type, ".jpg")
        with tempfile.TemporaryDirectory(prefix="findface_dl_") as tmp_dir:
            tmp_path = Path(tmp_dir) / f"{photo_id}{ext}"
            content_hash, file_size = self.drive_client.download_file(
                file_id=source_file_id,
                dest_path=tmp_path,
                max_bytes=self.settings.max_image_size_bytes,
                resource_key=resource_key,
            )
            processed = process_image_file(tmp_path, thumbnail_max_size=self.settings.thumbnail_max_size)
            storage_key = f"galleries/{gallery_id}/originals/{photo_id}{ext}"
            thumbnail_key = f"galleries/{gallery_id}/thumbnails/{photo_id}.jpg"
            self.storage.save_file(storage_key, tmp_path)
            self.storage.save_bytes(thumbnail_key, processed.thumbnail_bytes)

        return {
            "photo_id": photo_id,
            "storage_key": storage_key,
            "thumbnail_key": thumbnail_key,
            "content_hash": content_hash,
            "file_size": file_size,
            "width": processed.width,
            "height": processed.height,
            "taken_at": processed.taken_at,
        }

    def download_gallery_photos(self, gallery_id: uuid.UUID) -> Gallery:
        """Download all pending photos for a gallery using bounded worker threads."""
        token = gallery_id_ctx.set(str(gallery_id))
        try:
            gallery = self.gallery_repo.get_by_id(gallery_id)
            if gallery is None or gallery.status == GalleryStatus.DELETED:
                raise ValueError(f"Gallery {gallery_id} not found.")

            self.gallery_repo.update_status(gallery, GalleryStatus.DOWNLOADING, error_message=None)
            pending = self.photo_repo.list_by_status(gallery.id, (PhotoProcessingStatus.DISCOVERED,))
            if not pending:
                updated = self.gallery_repo.refresh_counters(gallery.id)
                assert updated is not None
                return updated

            concurrency = max(1, min(self.settings.google_drive_download_concurrency, len(pending)))
            photo_by_id: dict[uuid.UUID, Photo] = {p.id: p for p in pending}

            with ThreadPoolExecutor(max_workers=concurrency) as executor:
                future_map = {
                    executor.submit(
                        self._download_single_photo,
                        gallery.id,
                        photo.id,
                        photo.source_file_id,
                        photo.mime_type,
                        photo.original_filename,
                        gallery.source_resource_key,
                    ): photo.id
                    for photo in pending
                }
                for future in as_completed(future_map):
                    pid = future_map[future]
                    photo = photo_by_id[pid]
                    try:
                        outcome = future.result()
                        dup = self.photo_repo.find_duplicate_by_hash(
                            gallery_id=gallery.id,
                            content_hash=str(outcome["content_hash"]),
                            exclude_photo_id=photo.id,
                        )
                        if dup is not None and dup.storage_key and dup.thumbnail_key:
                            # Remove newly written duplicate files and share canonical storage keys
                            self.storage.delete(str(outcome["storage_key"]))
                            self.storage.delete(str(outcome["thumbnail_key"]))
                            self.photo_repo.mark_downloaded(
                                photo,
                                storage_key=dup.storage_key,
                                thumbnail_key=dup.thumbnail_key,
                                content_hash=str(outcome["content_hash"]),
                                file_size=int(outcome["file_size"]),  # type: ignore[arg-type]
                                width=int(outcome["width"]),  # type: ignore[arg-type]
                                height=int(outcome["height"]),  # type: ignore[arg-type]
                                taken_at=outcome["taken_at"],  # type: ignore[arg-type]
                            )
                        else:
                            self.photo_repo.mark_downloaded(
                                photo,
                                storage_key=str(outcome["storage_key"]),
                                thumbnail_key=str(outcome["thumbnail_key"]),
                                content_hash=str(outcome["content_hash"]),
                                file_size=int(outcome["file_size"]),  # type: ignore[arg-type]
                                width=int(outcome["width"]),  # type: ignore[arg-type]
                                height=int(outcome["height"]),  # type: ignore[arg-type]
                                taken_at=outcome["taken_at"],  # type: ignore[arg-type]
                            )
                    except (DriveError, ImageProcessingError, StorageError, OSError) as exc:
                        logger.warning("Failed downloading photo %s (%s): %s", photo.id, photo.original_filename, exc)
                        self.photo_repo.mark_failed(photo, str(exc))

            updated = self.gallery_repo.refresh_counters(gallery.id)
            assert updated is not None
            if updated.downloaded_files == 0 and updated.failed_files > 0:
                return self.gallery_repo.update_status(
                    updated,
                    GalleryStatus.FAILED,
                    error_message="All photo downloads failed. Check folder permissions and image formats.",
                )
            return updated
        finally:
            gallery_id_ctx.reset(token)
