from functools import lru_cache
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "Face Gallery"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:3000"

    # JWT Authentication
    jwt_secret_key: str = "dev-insecure-secret-change-in-production-min-32-chars"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 1440

    # Database & Redis
    database_url: str = "postgresql+psycopg://findface:findface_dev_password@localhost:5433/findface"
    redis_url: str = "redis://localhost:6379/0"

    # Storage
    storage_backend: str = "local"
    local_storage_path: str = "./storage"
    max_image_size_bytes: int = 52_428_800  # 50 MiB
    thumbnail_max_size: int = 640

    # Google Drive API v3
    google_drive_api_key: str = ""
    google_service_account_file: str = ""
    google_service_account_json: str = ""
    google_drive_request_timeout_seconds: int = 30
    google_drive_download_concurrency: int = 2

    # Immich
    immich_base_url: str = "http://localhost:2283/api"
    immich_api_key: str = ""
    immich_request_timeout_seconds: int = 60
    immich_poll_interval_seconds: int = 5
    immich_processing_timeout_seconds: int = 1800

    # Pagination
    default_page_size: int = 48
    max_page_size: int = 100

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        if isinstance(value, str):
            if value.startswith("postgres://"):
                return "postgresql+psycopg://" + value[len("postgres://") :]
            if value.startswith("postgresql://"):
                return "postgresql+psycopg://" + value[len("postgresql://") :]
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
