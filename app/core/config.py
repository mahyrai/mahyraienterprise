"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for mahyrAI Enterprise."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "mahyrAI Enterprise"
    app_version: str = "0.1.0"
    database_url: str = "sqlite+aiosqlite:///./data/mahyrai.db"
    default_workspace_slug: str = "default"
    default_workspace_name: str = "Default Workspace"
    data_dir: Path = Path("./data")
    safety_allow_destructive: bool = False


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
