from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.schemas.health import DependencyStatus, HealthResponse, ReadinessResponse
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.services.health.service import HealthService

router = APIRouter(tags=["health"])


def get_health_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthService:
    return HealthService(db=db, settings=settings)


@router.get("/health", response_model=HealthResponse)
def liveness(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Basic liveness probe."""
    return HealthResponse(status="ok", environment=settings.app_env)


@router.get("/health/ready", response_model=ReadinessResponse)
def readiness(
    response: Response,
    service: HealthService = Depends(get_health_service),
) -> ReadinessResponse:
    """Readiness probe verifying Postgres, Redis, and Immich connectivity."""
    checks = service.check_all()
    all_healthy = all(check.healthy for check in checks.values())
    if not all_healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ok" if all_healthy else "degraded",
        dependencies={
            name: DependencyStatus(healthy=check.healthy, detail=check.detail)
            for name, check in checks.items()
        },
    )
