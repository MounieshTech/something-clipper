"""Application settings loaded from environment variables."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the FastAPI clipper backend."""

    app_host: str = "0.0.0.0"
    app_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    frontend_url: str = "http://localhost:5173"
    database_url: str = "sqlite+aiosqlite:///./storage/clipper.db"
    storage_dir: Path = Path("storage")
    max_upload_mb: int = 500

    # Auth / FastAPI Users
    jwt_secret: str = "dev-change-this-secret-in-production"
    jwt_lifetime_seconds: int = 60 * 60 * 24 * 7  # 7 days
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    google_oauth_redirect_url: str = "http://localhost:5173/auth/google/callback"

    # Dev dummy login (disable in production so ONLY Google OAuth is allowed)
    enable_dev_auth: bool = True
    dev_user_email: str = "demo@example.com"
    dev_user_name: str = "Demo Creator"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def google_oauth_configured(self) -> bool:
        return bool(self.google_oauth_client_id and self.google_oauth_client_secret)

    @property
    def uploads_dir(self) -> Path:
        return self.storage_dir / "uploads"

    @property
    def outputs_dir(self) -> Path:
        return self.storage_dir / "outputs"


settings = Settings()
