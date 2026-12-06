"""Application settings loaded from environment variables."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SQLITE_PATH = REPO_ROOT / "forward_test.db"


class Settings(BaseSettings):
    """Runtime configuration for FastAPI backend and APScheduler."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = f"sqlite:///{DEFAULT_SQLITE_PATH}"
    app_write_key: str = ""
    auth_username: str = "kiran"
    auth_password: str = ""
    auth_secret_key: str = ""
    auth_token_ttl_hours: int = 168
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    enable_scheduler: bool = True
    quote_cache_ttl_sec: int = 60
    scan_period: str = "2y"

    def cors_origin_list(self) -> list[str]:
        origins = [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]
        return origins or ["*"]


settings = Settings()
