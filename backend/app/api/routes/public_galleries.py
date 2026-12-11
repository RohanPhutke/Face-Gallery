import re
from urllib.parse import quote
import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.schemas.gallery import (
    GalleryProgressResponse,
    PeopleListResponse,
    PersonResponse,
    PhotoErrorSample,
    PhotoListResponse,
    PhotoResponse,
    PublicGalleryResponse,
)
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.models.photo import Photo
from app.repositories.gallery_repository import GalleryRepository
from app.repositories.person_repository import PersonRepository
from app.repositories.photo_repository import PhotoRepository
from app.services.gallery.service import GalleryService
from app.services.storage import get_storage_backend
from app.services.storage.base import StorageBackend

router = APIRouter(prefix="/api/galleries/{public_token}", tags=["galleries-public"])


def get_public_gallery_service(db: Session = Depends(get_db)) -> GalleryService:
    return GalleryService(
        gallery_repo=GalleryRepository(db),
        photo_repo=PhotoRepository(db),
        person_repo=PersonRepository(db),
    )


def _safe_content_disposition(disposition: str, filename: str) -> str:
    ascii_fallback = re.sub(r'[^A-Za-z0-9._-]', "_", filename) or "photo.jpg"
    utf8_encoded = quote(filename, safe="")
    return f"{disposition}; filename=\"{ascii_fallback}\"; filename*=UTF-8''{utf8_encoded}"


def _serialize_photo(public_token: str, photo: Photo) -> PhotoResponse:
    base = f"/api/galleries/{public_token}/photos/{photo.id}"
    return PhotoResponse(
        id=photo.id,
        original_filename=photo.original_filename,
        mime_type=photo.mime_type,
        file_size=photo.file_size,
        width=photo.width,
        height=photo.height,
        taken_at=photo.taken_at,
        thumbnail_url=f"{base}/thumbnail",
        original_url=f"{base}/original",
        download_url=f"{base}/original?download=1",
    )


@router.get("", response_model=PublicGalleryResponse)
def get_public_gallery(
    public_token: str,
    service: GalleryService = Depends(get_public_gallery_service),
) -> PublicGalleryResponse:
    """Public unauthenticated gallery overview."""
    gallery = service.get_public_gallery(public_token)
    people_count = service.person_repo.count_by_gallery(gallery.id)
    return PublicGalleryResponse(
        public_token=gallery.public_token,
        title=gallery.title,
        status=gallery.status,
        total_files=gallery.total_files,
        downloaded_files=gallery.downloaded_files,
        imported_files=gallery.imported_files,
        processed_files=gallery.processed_files,
        failed_files=gallery.failed_files,
        people_count=people_count,
        error_message=gallery.error_message,
        created_at=gallery.created_at,
        updated_at=gallery.updated_at,
    )


@router.get("/progress", response_model=GalleryProgressResponse)
def get_gallery_progress(
    public_token: str,
    service: GalleryService = Depends(get_public_gallery_service),
) -> GalleryProgressResponse:
    """Public unauthenticated processing progress endpoint."""
    gallery = service.get_public_gallery(public_token)
    failed = service.get_recent_photo_errors(gallery.id, limit=10)
    return GalleryProgressResponse(
        public_token=gallery.public_token,
        status=gallery.status,
        total_files=gallery.total_files,
        downloaded_files=gallery.downloaded_files,
        imported_files=gallery.imported_files,
        processed_files=gallery.processed_files,
        failed_files=gallery.failed_files,
        error_message=gallery.error_message,
        recent_errors=[
            PhotoErrorSample(filename=p.original_filename, error_message=p.error_message or "")
            for p in failed
        ],
    )


@router.get("/people", response_model=PeopleListResponse)
def list_gallery_people(
    public_token: str,
    limit: int = Query(default=48, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    service: GalleryService = Depends(get_public_gallery_service),
) -> PeopleListResponse:
    """List detected individuals in this gallery sorted by photo count descending."""
    gallery = service.get_public_gallery(public_token)
    people = service.person_repo.list_by_gallery(gallery.id, limit=limit, offset=offset)
    total = service.person_repo.count_by_gallery(gallery.id)
    return PeopleListResponse(
        items=[
            PersonResponse(
                id=person.id,
                display_name=person.display_name,
                photo_count=person.photo_count,
                thumbnail_url=f"/api/galleries/{public_token}/people/{person.id}/thumbnail",
            )
            for person in people
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/people/{person_id}", response_model=PersonResponse)
def get_gallery_person(
    public_token: str,
    person_id: uuid.UUID,
    service: GalleryService = Depends(get_public_gallery_service),
) -> PersonResponse:
    """Retrieve a single detected individual scoped to the requested gallery."""
    gallery = service.get_public_gallery(public_token)
    person = service.get_public_person(gallery.id, person_id)
    return PersonResponse(
        id=person.id,
        display_name=person.display_name,
        photo_count=person.photo_count,
        thumbnail_url=f"/api/galleries/{public_token}/people/{person.id}/thumbnail",
    )


@router.get("/people/{person_id}/thumbnail")
def stream_person_thumbnail(
    public_token: str,
    person_id: uuid.UUID,
    service: GalleryService = Depends(get_public_gallery_service),
    storage: StorageBackend = Depends(get_storage_backend),
) -> StreamingResponse:
    """Stream the representative face thumbnail for an individual."""
    gallery = service.get_public_gallery(public_token)
    person = service.get_public_person(gallery.id, person_id)
    if not person.thumbnail_key or not storage.exists(person.thumbnail_key):
        raise NotFoundError("Person thumbnail not available.")

    return StreamingResponse(
        storage.open_stream(person.thumbnail_key),
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/people/{person_id}/photos", response_model=PhotoListResponse)
def list_person_photos(
    public_token: str,
    person_id: uuid.UUID,
    limit: int = Query(default=48, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    service: GalleryService = Depends(get_public_gallery_service),
) -> PhotoListResponse:
    """Paginated photographs associated with a specific individual in this gallery."""
    gallery = service.get_public_gallery(public_token)
    person = service.get_public_person(gallery.id, person_id)
    photos = service.person_repo.list_photos_for_person(gallery.id, person.id, limit=limit, offset=offset)
    total = service.person_repo.count_photos_for_person(gallery.id, person.id)
    return PhotoListResponse(
        items=[_serialize_photo(public_token, p) for p in photos],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/photos", response_model=PhotoListResponse)
def list_all_gallery_photos(
    public_token: str,
    limit: int = Query(default=48, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    service: GalleryService = Depends(get_public_gallery_service),
) -> PhotoListResponse:
    """Paginated All Photos view in chronological order (including photos without faces)."""
    gallery = service.get_public_gallery(public_token)
    photos = service.photo_repo.list_gallery_photos(gallery.id, limit=limit, offset=offset)
    total = service.photo_repo.count_gallery_photos(gallery.id)
    return PhotoListResponse(
        items=[_serialize_photo(public_token, p) for p in photos],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/photos/{photo_id}", response_model=PhotoResponse)
def get_photo_metadata(
    public_token: str,
    photo_id: uuid.UUID,
    service: GalleryService = Depends(get_public_gallery_service),
) -> PhotoResponse:
    """Retrieve metadata for a single photograph belonging to this gallery."""
    gallery = service.get_public_gallery(public_token)
    photo = service.get_public_photo(gallery.id, photo_id)
    return _serialize_photo(public_token, photo)


@router.get("/photos/{photo_id}/thumbnail")
def stream_photo_thumbnail(
    public_token: str,
    photo_id: uuid.UUID,
    service: GalleryService = Depends(get_public_gallery_service),
    storage: StorageBackend = Depends(get_storage_backend),
) -> StreamingResponse:
    """Stream the optimized JPEG thumbnail for a photograph."""
    gallery = service.get_public_gallery(public_token)
    photo = service.get_public_photo(gallery.id, photo_id)
    if not photo.thumbnail_key or not storage.exists(photo.thumbnail_key):
        raise NotFoundError("Thumbnail not available.")

    return StreamingResponse(
        storage.open_stream(photo.thumbnail_key),
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/photos/{photo_id}/original")
def stream_photo_original(
    public_token: str,
    photo_id: uuid.UUID,
    download: bool = Query(default=False),
    service: GalleryService = Depends(get_public_gallery_service),
    storage: StorageBackend = Depends(get_storage_backend),
) -> StreamingResponse:
    """Stream the original photograph for full-screen viewing or downloading."""
    gallery = service.get_public_gallery(public_token)
    photo = service.get_public_photo(gallery.id, photo_id)
    if not photo.storage_key or not storage.exists(photo.storage_key):
        raise NotFoundError("Original photograph not available.")

    disposition = "attachment" if download else "inline"
    headers = {
        "Content-Disposition": _safe_content_disposition(disposition, photo.original_filename),
        "Cache-Control": "public, max-age=86400",
    }
    if photo.file_size is not None:
        headers["Content-Length"] = str(photo.file_size)

    return StreamingResponse(
        storage.open_stream(photo.storage_key),
        media_type=photo.mime_type,
        headers=headers,
    )
