from pydantic import BaseModel


class DependencyStatus(BaseModel):
    healthy: bool
    detail: str


class HealthResponse(BaseModel):
    status: str
    environment: str


class ReadinessResponse(BaseModel):
    status: str
    dependencies: dict[str, DependencyStatus]
