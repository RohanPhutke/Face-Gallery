import uuid
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.person import Person, PersonPhoto
from app.models.photo import Photo, PhotoProcessingStatus


class PersonRepository:
    """Data access methods for gallery-scoped Person and PersonPhoto entities."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_gallery_and_id(self, gallery_id: uuid.UUID, person_id: uuid.UUID) -> Person | None:
        stmt = select(Person).where(Person.gallery_id == gallery_id, Person.id == person_id)
        return self.db.scalar(stmt)

    def list_by_gallery(self, gallery_id: uuid.UUID, limit: int = 100, offset: int = 0) -> list[Person]:
        stmt = (
            select(Person)
            .where(Person.gallery_id == gallery_id, Person.photo_count > 0)
            .order_by(Person.photo_count.desc(), Person.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt).all())

    def count_by_gallery(self, gallery_id: uuid.UUID) -> int:
        stmt = select(func.count(Person.id)).where(Person.gallery_id == gallery_id, Person.photo_count > 0)
        return int(self.db.scalar(stmt) or 0)

    def list_photos_for_person(
        self,
        gallery_id: uuid.UUID,
        person_id: uuid.UUID,
        limit: int = 48,
        offset: int = 0,
    ) -> list[Photo]:
        stmt = (
            select(Photo)
            .join(PersonPhoto, PersonPhoto.photo_id == Photo.id)
            .join(Person, Person.id == PersonPhoto.person_id)
            .where(
                Person.gallery_id == gallery_id,
                Person.id == person_id,
                Photo.gallery_id == gallery_id,
                Photo.processing_status != PhotoProcessingStatus.FAILED,
            )
            .order_by(
                func.coalesce(Photo.taken_at, Photo.created_at).asc(),
                Photo.original_filename.asc(),
            )
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt).all())

    def count_photos_for_person(self, gallery_id: uuid.UUID, person_id: uuid.UUID) -> int:
        stmt = (
            select(func.count(Photo.id))
            .join(PersonPhoto, PersonPhoto.photo_id == Photo.id)
            .join(Person, Person.id == PersonPhoto.person_id)
            .where(
                Person.gallery_id == gallery_id,
                Person.id == person_id,
                Photo.gallery_id == gallery_id,
                Photo.processing_status != PhotoProcessingStatus.FAILED,
            )
        )
        return int(self.db.scalar(stmt) or 0)

    def replace_gallery_people(
        self,
        gallery_id: uuid.UUID,
        person_mappings: dict[str, tuple[str | None, set[uuid.UUID]]],
    ) -> list[Person]:
        """Atomically replace Person and PersonPhoto rows for a gallery."""
        existing_person_ids = list(
            self.db.scalars(select(Person.id).where(Person.gallery_id == gallery_id)).all()
        )
        if existing_person_ids:
            self.db.execute(delete(PersonPhoto).where(PersonPhoto.person_id.in_(existing_person_ids)))
            self.db.execute(delete(Person).where(Person.gallery_id == gallery_id))

        created_people: list[Person] = []
        for immich_person_id, (thumbnail_key, photo_ids) in person_mappings.items():
            if not photo_ids:
                continue
            person = Person(
                gallery_id=gallery_id,
                immich_person_id=immich_person_id,
                thumbnail_key=thumbnail_key,
                photo_count=len(photo_ids),
            )
            self.db.add(person)
            self.db.flush()
            for photo_id in photo_ids:
                self.db.add(PersonPhoto(person_id=person.id, photo_id=photo_id))
            created_people.append(person)

        self.db.commit()
        return created_people
