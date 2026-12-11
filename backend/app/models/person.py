import uuid
from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Person(Base, TimestampMixin):
    """Represents a detected individual scoped strictly to one gallery."""

    __tablename__ = "people"
    __table_args__ = (
        UniqueConstraint("gallery_id", "immich_person_id", name="uq_people_gallery_immich_person"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    gallery_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("galleries.id", ondelete="CASCADE"), nullable=False, index=True)
    immich_person_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    thumbnail_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    photo_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    gallery = relationship("Gallery", back_populates="people")
    photo_links = relationship("PersonPhoto", back_populates="person", cascade="all, delete-orphan")


class PersonPhoto(Base):
    """Many-to-many link between a gallery-scoped Person and a Photo."""

    __tablename__ = "person_photos"
    __table_args__ = (
        UniqueConstraint("person_id", "photo_id", name="uq_person_photos_person_photo"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    person_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("people.id", ondelete="CASCADE"), nullable=False, index=True)
    photo_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("photos.id", ondelete="CASCADE"), nullable=False, index=True)

    person = relationship("Person", back_populates="photo_links")
    photo = relationship("Photo", back_populates="person_links")
