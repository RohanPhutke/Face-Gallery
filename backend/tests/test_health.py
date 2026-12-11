from fastapi.testclient import TestClient

from app.api.routes.health import get_health_service
from app.core.config import Settings
from app.services.health.service import DependencyCheck


class _HealthyStub:
    def check_all(self) -> dict[str, DependencyCheck]:
        return {
            "database": DependencyCheck(healthy=True, detail="ok"),
            "redis": DependencyCheck(healthy=True, detail="ok"),
            "immich": DependencyCheck(healthy=True, detail="ok"),
        }


class _DegradedStub:
    def check_all(self) -> dict[str, DependencyCheck]:
        return {
            "database": DependencyCheck(healthy=True, detail="ok"),
            "redis": DependencyCheck(healthy=False, detail="connection refused"),
            "immich": DependencyCheck(healthy=True, detail="ok"),
        }


def test_liveness(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_readiness_ok(client: TestClient) -> None:
    client.app.dependency_overrides[get_health_service] = lambda: _HealthyStub()
    resp = client.get("/health/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["dependencies"]["immich"]["healthy"] is True


def test_readiness_degraded_returns_503(client: TestClient) -> None:
    client.app.dependency_overrides[get_health_service] = lambda: _DegradedStub()
    resp = client.get("/health/ready")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["dependencies"]["redis"]["healthy"] is False


def test_settings_normalizes_render_postgres_urls() -> None:
    s1 = Settings(database_url="postgres://u:p@host:5432/db")
    s2 = Settings(database_url="postgresql://u:p@host:5432/db")
    assert s1.database_url == "postgresql+psycopg://u:p@host:5432/db"
    assert s2.database_url == "postgresql+psycopg://u:p@host:5432/db"
