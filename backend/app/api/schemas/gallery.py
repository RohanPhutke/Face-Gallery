from datetime import datetime
import uuid
from pydantic import BaseModel, Field

from app.models.gallery import GalleryStatus


class CreateGalleryRequest(BaseModel):
    source_folder_url: str = Field(min_length=10, max_length=2048)
    title: str | None = Field(default=None, max_length=255)


class CreatorGalleryResponse(BaseModel):
    id: uuid.UUID
    public_token: str
    title: str | None
    source_folder_url: str
    status: GalleryStatus
    total_files: int
    downloaded_files: int
    imported_files: int
    processed_files: int
    failed_files: int
    error_message: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CreatorGalleryListResponse(BaseModel):
    items: list[CreatorGalleryResponse]
    total: int
    limit: int
    offset: int


class PublicGalleryResponse(BaseModel):
    public_token: str
    title: str | None
    status: GalleryStatus
    total_files: int
    downloaded_files: int
    imported_files: int
    processed_files: int
    failed_files: int
    people_count: int
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class PhotoErrorSample(BaseModel):
    filename: str
    error_message: str


class GalleryProgressResponse(BaseModel):
    public_token: str
    status: GalleryStatus
    total_files: int
    downloaded_files: int
    imported_files: int
    processed_files: int
    failed_files: int
    error_message: str | None
    recent_errors: list[PhotoErrorSample] = Field(default_factory=list)


class PersonResponse(BaseModel):
    id: uuid.UUID
    display_name: str | None
    photo_count: int
    thumbnail_url: str


class PeopleListResponse(BaseModel):
    items: list[PersonResponse]
    total: int
    limit: int
    offset: int


class PhotoResponse(BaseModel):
    id: uuid.UUID
    original_filename: str
    mime_type: str
    file_size: int | None
    width: int | None
    height: int | None
    taken_at: datetime | None
    thumbnail_url: str
    original_url: str
    download_url: str


class PhotoListResponse(BaseModel):
    items: list[PhotoResponse]
    total: int
    limit: int
    offset: int
