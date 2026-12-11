from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class DriveFolderRef:
    folder_id: str
    resource_key: str | None = None


@dataclass(frozen=True)
class DriveFolderInfo:
    folder_id: str
    name: str
    resource_key: str | None = None


@dataclass(frozen=True)
class DriveImageFile:
    file_id: str
    parent_folder_id: str
    name: str
    mime_type: str
    size: int | None = None
    md5_checksum: str | None = None
    modified_time: datetime | None = None
    resource_key: str | None = None


@dataclass
class DriveScanResult:
    folder_info: DriveFolderInfo
    images: list[DriveImageFile] = field(default_factory=list)
    skipped_files: int = 0
    inaccessible_items: int = 0
    folders_scanned: int = 0
