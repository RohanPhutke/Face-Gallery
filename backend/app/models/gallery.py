from enum import Enum
import uuid
from sqlalchemy import Enum as SAEnum, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class GalleryStatus(str, Enum):
    CREATED = "CREATED"
    SCANNING = "SCANNING"
    DOWNLOADING = "DOWNLOADING"
    IMPORTING = "IMPORTING"
    PROCESSING = "PROCESSING"
    READY = "READY"
    FAILED = "FAILED"
    DELETED = "DELETED"


class Gallery(Base, TimestampMixin):
    """Represents a Google Drive-backed face-organized photo gallery."""

    __tablename__ = "galleries"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    public_token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)

    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_folder_url: Mapped[str] = mapped_column(Text, nullable=False)
    source_folder_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    source_resource_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    immich_album_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    status: Mapped[GalleryStatus] = mapped_column(
        SAEnum(GalleryStatus, native_enum=False, length=32),
        default=GalleryStatus.CREATED,
        nullable=False,
        index=True,
    )
    total_files: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    downloaded_files: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    imported_files: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    processed_files: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_files: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    owner = relationship("User", back_populates="galleries")
    photos = relationship("Photo", back_populates="gallery", cascade="all, delete-orphan")
    people = relationship("Person", back_populates="gallery", cascade="all, delete-orphan")
