from datetime import datetime
from enum import Enum
import uuid
from sqlalchemy import BigInteger, DateTime, Enum as SAEnum, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class PhotoProcessingStatus(str, Enum):
    DISCOVERED = "DISCOVERED"
    DOWNLOADED = "DOWNLOADED"
    IMPORTED = "IMPORTED"
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"


class Photo(Base, TimestampMixin):
    """Represents a single imported photograph belonging to one gallery."""

    __tablename__ = "photos"
    __table_args__ = (
        UniqueConstraint("gallery_id", "source_file_id", name="uq_photos_gallery_source_file"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    gallery_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("galleries.id", ondelete="CASCADE"), nullable=False, index=True)

    source_file_id: Mapped[str] = mapped_column(String(255), nullable=False)
    source_folder_id: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)

    storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    thumbnail_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    taken_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)

    immich_asset_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    processing_status: Mapped[PhotoProcessingStatus] = mapped_column(
        SAEnum(PhotoProcessingStatus, native_enum=False, length=32),
        default=PhotoProcessingStatus.DISCOVERED,
        nullable=False,
        index=True,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    gallery = relationship("Gallery", back_populates="photos")
    person_links = relationship("PersonPhoto", back_populates="photo", cascade="all, delete-orphan")
