"""Initial schema for users, galleries, photos, people, and person_photos.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-10 00:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=True),
        sa.Column("password_hash", sa.String(length=512), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "galleries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("public_token", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=True),
        sa.Column("source_folder_url", sa.Text(), nullable=False),
        sa.Column("source_folder_id", sa.String(length=255), nullable=False),
        sa.Column("source_resource_key", sa.String(length=255), nullable=True),
        sa.Column("immich_album_id", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("total_files", sa.Integer(), nullable=False),
        sa.Column("downloaded_files", sa.Integer(), nullable=False),
        sa.Column("imported_files", sa.Integer(), nullable=False),
        sa.Column("processed_files", sa.Integer(), nullable=False),
        sa.Column("failed_files", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_galleries_owner_id", "galleries", ["owner_id"], unique=False)
    op.create_index("ix_galleries_public_token", "galleries", ["public_token"], unique=True)
    op.create_index("ix_galleries_source_folder_id", "galleries", ["source_folder_id"], unique=False)
    op.create_index("ix_galleries_status", "galleries", ["status"], unique=False)

    op.create_table(
        "photos",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("gallery_id", sa.Uuid(), nullable=False),
        sa.Column("source_file_id", sa.String(length=255), nullable=False),
        sa.Column("source_folder_id", sa.String(length=255), nullable=False),
        sa.Column("original_filename", sa.String(length=512), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=True),
        sa.Column("thumbnail_key", sa.String(length=512), nullable=True),
        sa.Column("content_hash", sa.String(length=128), nullable=True),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("taken_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("immich_asset_id", sa.String(length=64), nullable=True),
        sa.Column("processing_status", sa.String(length=32), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["gallery_id"], ["galleries.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("gallery_id", "source_file_id", name="uq_photos_gallery_source_file"),
    )
    op.create_index("ix_photos_gallery_id", "photos", ["gallery_id"], unique=False)
    op.create_index("ix_photos_content_hash", "photos", ["content_hash"], unique=False)
    op.create_index("ix_photos_immich_asset_id", "photos", ["immich_asset_id"], unique=False)
    op.create_index("ix_photos_processing_status", "photos", ["processing_status"], unique=False)
    op.create_index("ix_photos_taken_at", "photos", ["taken_at"], unique=False)

    op.create_table(
        "people",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("gallery_id", sa.Uuid(), nullable=False),
        sa.Column("immich_person_id", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=True),
        sa.Column("thumbnail_key", sa.String(length=512), nullable=True),
        sa.Column("photo_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["gallery_id"], ["galleries.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("gallery_id", "immich_person_id", name="uq_people_gallery_immich_person"),
    )
    op.create_index("ix_people_gallery_id", "people", ["gallery_id"], unique=False)
    op.create_index("ix_people_immich_person_id", "people", ["immich_person_id"], unique=False)

    op.create_table(
        "person_photos",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("person_id", sa.Uuid(), nullable=False),
        sa.Column("photo_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["person_id"], ["people.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["photo_id"], ["photos.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("person_id", "photo_id", name="uq_person_photos_person_photo"),
    )
    op.create_index("ix_person_photos_person_id", "person_photos", ["person_id"], unique=False)
    op.create_index("ix_person_photos_photo_id", "person_photos", ["photo_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_person_photos_photo_id", table_name="person_photos")
    op.drop_index("ix_person_photos_person_id", table_name="person_photos")
    op.drop_table("person_photos")

    op.drop_index("ix_people_immich_person_id", table_name="people")
    op.drop_index("ix_people_gallery_id", table_name="people")
    op.drop_table("people")

    op.drop_index("ix_photos_taken_at", table_name="photos")
    op.drop_index("ix_photos_processing_status", table_name="photos")
    op.drop_index("ix_photos_immich_asset_id", table_name="photos")
    op.drop_index("ix_photos_content_hash", table_name="photos")
    op.drop_index("ix_photos_gallery_id", table_name="photos")
    op.drop_table("photos")

    op.drop_index("ix_galleries_status", table_name="galleries")
    op.drop_index("ix_galleries_source_folder_id", table_name="galleries")
    op.drop_index("ix_galleries_public_token", table_name="galleries")
    op.drop_index("ix_galleries_owner_id", table_name="galleries")
    op.drop_table("galleries")

    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
