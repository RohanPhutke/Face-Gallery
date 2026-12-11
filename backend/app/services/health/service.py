from dataclasses import dataclass
import httpx
import redis
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings


@dataclass
class DependencyCheck:
    healthy: bool
    detail: str


class HealthService:
    """Checks connectivity to PostgreSQL, Redis, and Immich."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def check_database(self) -> DependencyCheck:
        try:
            self.db.execute(text("SELECT 1"))
            return DependencyCheck(healthy=True, detail="ok")
        except Exception as exc:
            return DependencyCheck(healthy=False, detail=str(exc))

    def check_redis(self) -> DependencyCheck:
        try:
            client = redis.Redis.from_url(self.settings.redis_url, socket_connect_timeout=2, socket_timeout=2)
            pong = client.ping()
            client.close()
            return DependencyCheck(healthy=bool(pong), detail="ok" if pong else "no pong")
        except Exception as exc:
            return DependencyCheck(healthy=False, detail=str(exc))

    def check_immich(self) -> DependencyCheck:
        base = self.settings.immich_base_url.rstrip("/")
        ping_url = f"{base}/server/ping"
        try:
            with httpx.Client(timeout=3.0) as client:
                response = client.get(ping_url)
            if response.status_code == 200:
                return DependencyCheck(healthy=True, detail="ok")
            return DependencyCheck(healthy=False, detail=f"HTTP {response.status_code}")
        except Exception as exc:
            return DependencyCheck(healthy=False, detail=str(exc))

    def check_all(self) -> dict[str, DependencyCheck]:
        return {
            "database": self.check_database(),
            "redis": self.check_redis(),
            "immich": self.check_immich(),
        }
