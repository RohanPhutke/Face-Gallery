from collections import defaultdict
from pathlib import Path
import tempfile
import uuid

from app.core.logging import gallery_id_ctx, get_logger
from app.models.gallery import Gallery, GalleryStatus
from app.models.photo import Photo, PhotoProcessingStatus
from app.repositories.gallery_repository import GalleryRepository
from app.repositories.person_repository import PersonRepository
from app.repositories.photo_repository import PhotoRepository
from app.services.immich.client import ImmichClient
from app.services.immich.exceptions import ImmichError
from app.services.immich.schemas import ImmichFace
from app.services.photo.image_processor import ImageProcessingError, crop_face_thumbnail
from app.services.storage.base import StorageBackend

logger = get_logger(__name__)


class PeopleSyncService:
    """Synchronizes Immich face clusters into gallery-isolated Person and PersonPhoto records."""

    def __init__(
        self,
        gallery_repo: GalleryRepository,
        photo_repo: PhotoRepository,
        person_repo: PersonRepository,
        immich_client: ImmichClient,
        storage: StorageBackend,
    ) -> None:
        self.gallery_repo = gallery_repo
        self.photo_repo = photo_repo
        self.person_repo = person_repo
        self.immich_client = immich_client
        self.storage = storage

    def _build_person_thumbnail(
        self,
        gallery_id: uuid.UUID,
        immich_person_id: str,
        candidates: list[tuple[Photo, ImmichFace]],
    ) -> str | None:
        """Crop the representative face avatar strictly from a photo belonging to this gallery."""
        thumb_key = f"galleries/{gallery_id}/people/{immich_person_id}.jpg"

        # Prefer the largest detected face box inside this gallery
        ranked = sorted(
            candidates,
            key=lambda pair: max(1, (pair[1].x2 - pair[1].x1) * (pair[1].y2 - pair[1].y1)),
            reverse=True,
        )

        for photo, face in ranked:
            if not photo.storage_key:
                continue
            local_path = self.storage.get_local_path(photo.storage_key)
            if local_path is not None:
                try:
                    crop_bytes = self._crop_scaled(local_path, photo, face)
                    self.storage.save_bytes(thumb_key, crop_bytes)
                    return thumb_key
                except ImageProcessingError as exc:
                    logger.warning("Face crop failed for photo %s: %s", photo.id, exc)
            else:
                try:
                    with tempfile.TemporaryDirectory(prefix="findface_crop_") as tmp_dir:
                        tmp_path = Path(tmp_dir) / Path(photo.original_filename).name
                        with tmp_path.open("wb") as fh:
                            for chunk in self.storage.open_stream(photo.storage_key):
                                fh.write(chunk)
                        crop_bytes = self._crop_scaled(tmp_path, photo, face)
                        self.storage.save_bytes(thumb_key, crop_bytes)
                        return thumb_key
                except Exception as exc:
                    logger.warning("Remote face crop failed for photo %s: %s", photo.id, exc)

        # Fallback to Immich thumbnail endpoint only if local crop was unavailable
        raw_bytes = self.immich_client.get_person_thumbnail(immich_person_id)
        if raw_bytes:
            self.storage.save_bytes(thumb_key, raw_bytes)
            return thumb_key
        return None

    @staticmethod
    def _crop_scaled(image_path: Path, photo: Photo, face: ImmichFace) -> bytes:
        x1, y1, x2, y2 = face.x1, face.y1, face.x2, face.y2
        if (
            photo.width
            and photo.height
            and face.image_width > 0
            and face.image_height > 0
            and (photo.width != face.image_width or photo.height != face.image_height)
        ):
            scale_x = photo.width / face.image_width
            scale_y = photo.height / face.image_height
            x1 = int(x1 * scale_x)
            y1 = int(y1 * scale_y)
            x2 = int(x2 * scale_x)
            y2 = int(y2 * scale_y)
        return crop_face_thumbnail(image_path, x1, y1, x2, y2)

    def sync_gallery_people(self, gallery_id: uuid.UUID) -> Gallery:
        """Query Immich faces for each imported photo in this gallery and persist isolated people."""
        token = gallery_id_ctx.set(str(gallery_id))
        try:
            gallery = self.gallery_repo.get_by_id(gallery_id)
            if gallery is None or gallery.status == GalleryStatus.DELETED:
                raise ValueError(f"Gallery {gallery_id} not found.")

            imported_photos = self.photo_repo.list_by_status(
                gallery.id,
                (PhotoProcessingStatus.IMPORTED, PhotoProcessingStatus.PROCESSED),
            )
            if not imported_photos:
                return self.gallery_repo.update_status(
                    gallery,
                    GalleryStatus.FAILED,
                    error_message="No imported photos available for people synchronization.",
                )

            person_photos: dict[str, set[uuid.UUID]] = defaultdict(set)
            person_face_candidates: dict[str, list[tuple[Photo, ImmichFace]]] = defaultdict(list)

            for photo in imported_photos:
                if not photo.immich_asset_id:
                    continue
                faces = self.immich_client.get_asset_faces(photo.immich_asset_id)
                for face in faces:
                    if not face.person_id:
                        continue
                    person_photos[face.person_id].add(photo.id)
                    person_face_candidates[face.person_id].append((photo, face))
                if photo.processing_status != PhotoProcessingStatus.PROCESSED:
                    self.photo_repo.mark_processed(photo)

            person_mappings: dict[str, tuple[str | None, set[uuid.UUID]]] = {}
            for immich_person_id, photo_ids in person_photos.items():
                thumb_key = self._build_person_thumbnail(
                    gallery.id,
                    immich_person_id,
                    person_face_candidates[immich_person_id],
                )
                person_mappings[immich_person_id] = (thumb_key, photo_ids)

            created_people = self.person_repo.replace_gallery_people(gallery.id, person_mappings)
            updated = self.gallery_repo.refresh_counters(gallery.id)
            assert updated is not None

            if updated.processed_files == 0:
                return self.gallery_repo.update_status(
                    updated,
                    GalleryStatus.FAILED,
                    error_message="Face processing produced zero processed photographs.",
                )

            ready_gallery = self.gallery_repo.update_status(updated, GalleryStatus.READY, error_message=None)
            logger.info(
                "Gallery %s READY: %d processed photos, %d people detected.",
                gallery.id,
                ready_gallery.processed_files,
                len(created_people),
            )
            return ready_gallery
        except ImmichError as exc:
            gallery = self.gallery_repo.get_by_id(gallery_id)
            if gallery is not None:
                self.gallery_repo.update_status(gallery, GalleryStatus.FAILED, error_message=str(exc))
            raise
        finally:
            gallery_id_ctx.reset(token)
