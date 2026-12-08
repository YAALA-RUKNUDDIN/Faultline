"""Centralized configuration for FAULTLINE."""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FAULTLINE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "development"
    llm_mode: Literal["auto", "gemini", "deterministic"] = "auto"
    gemini_model: str = "gemini-2.5-flash"
    gemini_api_key: str | None = Field(default=None, validation_alias="GEMINI_API_KEY")
    gemini_timeout_seconds: float = 15.0
    circuit_breaker_threshold: int = 2
    circuit_breaker_cooldown_seconds: float = 45.0

    database_url: str = "sqlite:///./faultline.db"
    api_key: str = "faultline-dev-operator-key"
    webhook_secret: str = "faultline-dev-hmac-secret"
    require_api_key: bool = False  # Enforced when enabled or on explicit security-checked endpoints
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"

    data_dir: Path = Path("data")
    artifacts_dir: Path = Path("data/artifacts")
    webhook_sink_path: Path = Path("data/webhook_sink.jsonl")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
