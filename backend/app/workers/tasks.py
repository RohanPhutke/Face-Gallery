import uuid

from app.core.config import get_settings
from app.core.logging import gallery_id_ctx, get_logger, job_id_ctx
from app.db.session import SessionLocal
from app.models.gallery import GalleryStatus
from app.repositories.gallery_repository import GalleryRepository
from app.repositories.person_repository import PersonRepository
from app.repositories.photo_repository import PhotoRepository
from app.services.google_drive.client import build_drive_client
from app.services.immich.client import HttpxImmichClient
from app.services.immich.processing_service import ImmichProcessingService
from app.services.people.sync_service import PeopleSyncService
from app.services.photo.ingestion_service import IngestionService
from app.services.storage import get_storage_backend
from app.workers.celery_app import celery_app

logger = get_logger(__name__)


@celery_app.task(name="findface.ping")
def ping_task() -> str:
    """Simple smoke-test task verifying Celery worker connectivity."""
    logger.info("Executed ping_task")
    return "pong"


@celery_app.task(bind=True, name="findface.process_gallery_pipeline")
def process_gallery_pipeline_task(self, gallery_id_str: str) -> str:
    """Run the full gallery ingestion and Immich face-recognition pipeline."""
    gallery_token = gallery_id_ctx.set(gallery_id_str)
    job_token = job_id_ctx.set(self.request.id or "manual")
    settings = get_settings()

    try:
        gallery_id = uuid.UUID(gallery_id_str)
        storage = get_storage_backend()

        with SessionLocal() as db:
            gallery_repo = GalleryRepository(db)
            photo_repo = PhotoRepository(db)
            person_repo = PersonRepository(db)

            drive_client = build_drive_client(settings)
            immich_client = HttpxImmichClient(
                base_url=settings.immich_base_url,
                api_key=settings.immich_api_key,
                timeout_seconds=float(settings.immich_request_timeout_seconds),
            )

            ingestion = IngestionService(gallery_repo, photo_repo, drive_client, storage, settings)
            immich_proc = ImmichProcessingService(gallery_repo, photo_repo, immich_client, storage, settings)
            people_sync = PeopleSyncService(gallery_repo, photo_repo, person_repo, immich_client, storage)

            gallery = gallery_repo.get_by_id(gallery_id)
            if gallery is None or gallery.status == GalleryStatus.DELETED:
                return GalleryStatus.DELETED.value

            # Step 1 & 2: Scan Drive & Download Photos
            if gallery.total_files == 0 or gallery.status in (GalleryStatus.CREATED, GalleryStatus.SCANNING):
                gallery = ingestion.scan_gallery(gallery_id)
                if gallery.status == GalleryStatus.FAILED:
                    return gallery.status.value

            gallery = ingestion.download_gallery_photos(gallery_id)
            if gallery.status == GalleryStatus.FAILED:
                return gallery.status.value

            # Step 3: Import to Immich
            gallery = immich_proc.import_gallery_photos(gallery_id)
            if gallery.status == GalleryStatus.FAILED:
                return gallery.status.value

            # Step 4: Wait for Immich face detection & recognition
            gallery = immich_proc.wait_for_face_processing(gallery_id)
            if gallery.status == GalleryStatus.FAILED:
                return gallery.status.value

            # Step 5: Sync people & face-to-photo mappings scoped strictly to this gallery
            gallery = people_sync.sync_gallery_people(gallery_id)
            return gallery.status.value
    except Exception as exc:
        logger.exception("Pipeline failed for gallery %s: %s", gallery_id_str, exc)
        with SessionLocal() as db:
            repo = GalleryRepository(db)
            gallery = repo.get_by_id(uuid.UUID(gallery_id_str))
            if gallery is not None and gallery.status != GalleryStatus.DELETED:
                repo.update_status(gallery, GalleryStatus.FAILED, error_message=str(exc))
        raise
    finally:
        job_id_ctx.reset(job_token)
        gallery_id_ctx.reset(gallery_token)


@celery_app.task(name="findface.delete_gallery_cleanup")
def delete_gallery_cleanup_task(gallery_id_str: str, immich_album_id: str | None, asset_ids: list[str]) -> None:
    """Remove stored media files and Immich assets/album for a deleted gallery."""
    settings = get_settings()
    storage = get_storage_backend()
    storage.delete_prefix(f"galleries/{gallery_id_str}")

    if settings.immich_api_key:
        immich_client = HttpxImmichClient(
            base_url=settings.immich_base_url,
            api_key=settings.immich_api_key,
            timeout_seconds=float(settings.immich_request_timeout_seconds),
        )
        if immich_album_id:
            immich_client.delete_album(immich_album_id)
        if asset_ids:
            immich_client.delete_assets(asset_ids, force=True)
