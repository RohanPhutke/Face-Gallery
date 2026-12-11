from datetime import datetime, timezone
from pathlib import Path
import tempfile
import time
import uuid

from app.core.config import Settings
from app.core.logging import gallery_id_ctx, get_logger
from app.models.gallery import Gallery, GalleryStatus
from app.models.photo import PhotoProcessingStatus
from app.repositories.gallery_repository import GalleryRepository
from app.repositories.photo_repository import PhotoRepository
from app.services.immich.client import ImmichClient
from app.services.immich.exceptions import ImmichAuthError, ImmichError, ImmichTimeoutError
from app.services.storage.base import StorageBackend

logger = get_logger(__name__)

_WATCHED_QUEUES = (
    "faceDetection",
    "facialRecognition",
    "metadataExtraction",
    "thumbnailGeneration",
)


class ImmichProcessingService:
    """Uploads gallery photos to Immich and waits for background face recognition queues."""

    def __init__(
        self,
        gallery_repo: GalleryRepository,
        photo_repo: PhotoRepository,
        immich_client: ImmichClient,
        storage: StorageBackend,
        settings: Settings,
    ) -> None:
        self.gallery_repo = gallery_repo
        self.photo_repo = photo_repo
        self.immich_client = immich_client
        self.storage = storage
        self.settings = settings

    def _upload_photo_file(self, gallery_id: uuid.UUID, photo_id: uuid.UUID, storage_key: str, filename: str, mime_type: str, taken_at: datetime | None, created_at: datetime) -> str:
        local_path = self.storage.get_local_path(storage_key)
        ts = taken_at or created_at or datetime.now(timezone.utc)

        if local_path is not None:
            result = self.immich_client.upload_asset(
                file_path=local_path,
                device_asset_id=f"{gallery_id}:{photo_id}",
                device_id="findface-backend",
                file_created_at=ts,
                file_modified_at=ts,
                filename=filename,
                mime_type=mime_type,
            )
            return result.asset_id

        # Non-local storage fallback: stream to temporary file before uploading
        ext = Path(filename).suffix or ".jpg"
        with tempfile.TemporaryDirectory(prefix="findface_up_") as tmp_dir:
            tmp_path = Path(tmp_dir) / f"{photo_id}{ext}"
            with tmp_path.open("wb") as fh:
                for chunk in self.storage.open_stream(storage_key):
                    fh.write(chunk)
            result = self.immich_client.upload_asset(
                file_path=tmp_path,
                device_asset_id=f"{gallery_id}:{photo_id}",
                device_id="findface-backend",
                file_created_at=ts,
                file_modified_at=ts,
                filename=filename,
                mime_type=mime_type,
            )
            return result.asset_id

    def import_gallery_photos(self, gallery_id: uuid.UUID) -> Gallery:
        """Upload all DOWNLOADED photos in the gallery to Immich and attach them to an album."""
        token = gallery_id_ctx.set(str(gallery_id))
        try:
            gallery = self.gallery_repo.get_by_id(gallery_id)
            if gallery is None or gallery.status == GalleryStatus.DELETED:
                raise ValueError(f"Gallery {gallery_id} not found.")

            self.gallery_repo.update_status(gallery, GalleryStatus.IMPORTING, error_message=None)

            album_id = gallery.immich_album_id
            if not album_id:
                album_name = f"FindFace - {gallery.title or gallery.source_folder_id} ({str(gallery.id)[:8]})"
                album_id = self.immich_client.create_album(album_name)
                gallery = self.gallery_repo.update_status(
                    gallery,
                    GalleryStatus.IMPORTING,
                    immich_album_id=album_id,
                )

            to_import = self.photo_repo.list_by_status(gallery.id, (PhotoProcessingStatus.DOWNLOADED,))
            newly_imported_asset_ids: list[str] = []

            for photo in to_import:
                if not photo.storage_key:
                    self.photo_repo.mark_failed(photo, "Missing storage_key prior to Immich upload.")
                    continue
                try:
                    asset_id = self._upload_photo_file(
                        gallery_id=gallery.id,
                        photo_id=photo.id,
                        storage_key=photo.storage_key,
                        filename=photo.original_filename,
                        mime_type=photo.mime_type,
                        taken_at=photo.taken_at,
                        created_at=photo.created_at,
                    )
                    self.photo_repo.mark_imported(photo, asset_id)
                    newly_imported_asset_ids.append(asset_id)
                except ImmichError as exc:
                    logger.warning("Immich upload failed for photo %s: %s", photo.id, exc)
                    self.photo_repo.mark_failed(photo, str(exc))

            if newly_imported_asset_ids and album_id:
                try:
                    self.immich_client.add_assets_to_album(album_id, newly_imported_asset_ids)
                except ImmichError as exc:
                    logger.warning("Could not attach assets to Immich album %s: %s", album_id, exc)

            updated = self.gallery_repo.refresh_counters(gallery.id)
            assert updated is not None
            if updated.imported_files == 0:
                return self.gallery_repo.update_status(
                    updated,
                    GalleryStatus.FAILED,
                    error_message="No photographs could be imported into Immich.",
                )

            return self.gallery_repo.update_status(updated, GalleryStatus.PROCESSING)
        finally:
            gallery_id_ctx.reset(token)

    def wait_for_face_processing(self, gallery_id: uuid.UUID) -> Gallery:
        """Poll Immich background job queues until face detection and recognition settle."""
        token = gallery_id_ctx.set(str(gallery_id))
        try:
            gallery = self.gallery_repo.get_by_id(gallery_id)
            if gallery is None or gallery.status == GalleryStatus.DELETED:
                raise ValueError(f"Gallery {gallery_id} not found.")

            self.gallery_repo.update_status(gallery, GalleryStatus.PROCESSING, error_message=None)

            deadline = time.monotonic() + self.settings.immich_processing_timeout_seconds
            poll_interval = max(0.0, float(self.settings.immich_poll_interval_seconds))
            consecutive_idle = 0

            while True:
                try:
                    queues = self.immich_client.get_job_queues()
                    watched = [queues[name] for name in _WATCHED_QUEUES if name in queues]
                    all_idle = all(q.is_idle for q in watched)
                except ImmichAuthError:
                    raise
                except ImmichError as exc:
                    # Immich may briefly restart or drop connections under load; keep polling until deadline.
                    logger.warning("Transient Immich error while polling queues (retrying): %s", exc)
                    all_idle = False
                    consecutive_idle = 0

                if all_idle:
                    consecutive_idle += 1
                    # Require two consecutive idle observations so faceDetection -> facialRecognition handoff is not missed.
                    if consecutive_idle >= 2:
                        logger.info("Immich face queues idle; proceeding to people synchronization.")
                        return gallery
                else:
                    consecutive_idle = 0

                if time.monotonic() >= deadline:
                    raise ImmichTimeoutError("Timed out waiting for Immich face recognition queues to finish.")

                if poll_interval > 0:
                    time.sleep(poll_interval)
        except ImmichError as exc:
            gallery = self.gallery_repo.get_by_id(gallery_id)
            if gallery is not None:
                self.gallery_repo.update_status(gallery, GalleryStatus.FAILED, error_message=str(exc))
            raise
        finally:
            gallery_id_ctx.reset(token)
