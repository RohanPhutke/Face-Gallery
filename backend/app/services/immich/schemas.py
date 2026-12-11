from dataclasses import dataclass


@dataclass(frozen=True)
class ImmichUploadResult:
    asset_id: str
    status: str  # "created" | "duplicate" | "replaced"


@dataclass(frozen=True)
class ImmichFace:
    face_id: str
    person_id: str | None
    x1: int
    y1: int
    x2: int
    y2: int
    image_width: int
    image_height: int


@dataclass(frozen=True)
class ImmichQueueCounts:
    name: str
    active: int
    waiting: int
    delayed: int
    failed: int

    @property
    def is_idle(self) -> bool:
        return self.active == 0 and self.waiting == 0 and self.delayed == 0
