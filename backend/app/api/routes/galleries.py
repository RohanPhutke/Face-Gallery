import uuid
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.api.schemas.gallery import (
    CreateGalleryRequest,
    CreatorGalleryListResponse,
    CreatorGalleryResponse,
)
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.repositories.gallery_repository import GalleryRepository
from app.repositories.person_repository import PersonRepository
from app.repositories.photo_repository import PhotoRepository
from app.services.gallery.service import GalleryService
from app.services.google_drive.client import build_drive_client, has_drive_credentials
from app.workers.tasks import delete_gallery_cleanup_task, process_gallery_pipeline_task

router = APIRouter(prefix="/api", tags=["galleries-creator"])


def get_creator_gallery_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GalleryService:
    drive_client = build_drive_client(settings) if has_drive_credentials(settings) else None
    return GalleryService(
        gallery_repo=GalleryRepository(db),
        photo_repo=PhotoRepository(db),
        person_repo=PersonRepository(db),
        drive_client=drive_client,
        enqueue_pipeline=lambda gid: process_gallery_pipeline_task.delay(gid),
        enqueue_cleanup=lambda gid, album_id, asset_ids: delete_gallery_cleanup_task.delay(gid, album_id, asset_ids),
    )


@router.post("/galleries", response_model=CreatorGalleryResponse, status_code=status.HTTP_201_CREATED)
def create_gallery(
    payload: CreateGalleryRequest,
    current_user: User = Depends(get_current_user),
    service: GalleryService = Depends(get_creator_gallery_service),
) -> CreatorGalleryResponse:
    """Create a new face-organized gallery from a public Google Drive folder (JWT required)."""
    gallery = service.create_gallery(
        owner=current_user,
        source_folder_url=payload.source_folder_url,
        title=payload.title,
    )
    return CreatorGalleryResponse.model_validate(gallery)


@router.get("/my/galleries", response_model=CreatorGalleryListResponse)
def list_my_galleries(
    limit: int = Query(default=24, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: GalleryService = Depends(get_creator_gallery_service),
) -> CreatorGalleryListResponse:
    """List galleries created by the authenticated user."""
    items, total = service.list_owner_galleries(current_user, limit=limit, offset=offset)
    return CreatorGalleryListResponse(
        items=[CreatorGalleryResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/galleries/{gallery_id}/retry", response_model=CreatorGalleryResponse)
def retry_gallery(
    gallery_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: GalleryService = Depends(get_creator_gallery_service),
) -> CreatorGalleryResponse:
    """Retry recoverable failures for an owned gallery."""
    gallery = service.retry_gallery(current_user, gallery_id)
    return CreatorGalleryResponse.model_validate(gallery)


@router.delete("/galleries/{gallery_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_gallery(
    gallery_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: GalleryService = Depends(get_creator_gallery_service),
) -> None:
    """Delete an owned gallery and schedule storage/Immich cleanup."""
    service.delete_gallery(current_user, gallery_id)
