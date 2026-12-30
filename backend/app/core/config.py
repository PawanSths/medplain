"""Environment-based configuration. Every variable is prefixed with MEDPLAIN_."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MEDPLAIN_", env_file=str(PROJECT_DIR / ".env"), extra="ignore")

    data_dir: Path = PROJECT_DIR / "data"
    host: str = "127.0.0.1"
    port: int = 8000
    allowed_hosts: str = "localhost,127.0.0.1"
    dev_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    frontend_dist: Path = PROJECT_DIR / "frontend" / "dist"
    log_level: str = "INFO"

    # Upload limits
    max_upload_mb: int = 15
    max_pages: int = 15
    max_image_pixels: int = 40_000_000
    processing_timeout_s: int = 180
    worker_memory_mb: int = 2048

    # Encryption: "keyring" (operating-system credential store), "env", or "off"
    key_source: str = "keyring"
    encryption_key: str = ""

    # OCR: auto | tesseract | rapidocr | none
    ocr_engine: str = "auto"
    tesseract_cmd: str = ""

    # External sources
    http_timeout_s: float = 12.0
    cache_hours: int = 24
    openfda_api_key: str = ""
    medlineplus_url: str = "https://wsearch.nlm.nih.gov/ws/query"
    connect_url: str = "https://connect.medlineplus.gov/service"
    openfda_url: str = "https://api.fda.gov/drug/label.json"

    # AI (all optional)
    anthropic_url: str = "https://api.anthropic.com"
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    gemini_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    gemini_api_key: str = ""
    ai_timeout_s: float = 120.0

    @property
    def db_url(self) -> str:
        return f"sqlite:///{(self.data_dir / 'medplain.db').as_posix()}"

    @property
    def files_dir(self) -> Path:
        return self.data_dir / "files"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    s.files_dir.mkdir(parents=True, exist_ok=True)
    return s
