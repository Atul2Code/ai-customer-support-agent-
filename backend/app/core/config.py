import logging
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env files."""

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"

    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'support_agent.db').as_posix()}"
    CHROMA_PERSIST_DIR: str = str(BACKEND_DIR / "chroma_db")
    CHROMA_COLLECTION_NAME: str = "knowledge_base"
    UPLOAD_DIR: str = str(BACKEND_DIR / "uploads")

    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    CHUNK_SIZE: int = 650
    CHUNK_OVERLAP: int = 80
    RAG_TOP_K: int = 4
    RAG_SIMILARITY_THRESHOLD: float = 0.25

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    MAX_UPLOAD_SIZE_MB: int = 20
    LOG_LEVEL: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=[str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def resolved_chroma_dir(self) -> Path:
        p = Path(self.CHROMA_PERSIST_DIR)
        return p if p.is_absolute() else (BACKEND_DIR / p).resolve()

    @property
    def resolved_upload_dir(self) -> Path:
        p = Path(self.UPLOAD_DIR)
        return p if p.is_absolute() else (BACKEND_DIR / p).resolve()

    @property
    def is_gemini_configured(self) -> bool:
        key = (self.GEMINI_API_KEY or "").strip()
        return bool(key) and key != "your_gemini_api_key_here"


settings = Settings()


def configure_logging() -> None:
    logging.basicConfig(
        level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def validate_startup_environment() -> List[str]:
    """Ensure required directories exist and report any configuration warnings."""
    warnings: List[str] = []
    settings.resolved_chroma_dir.mkdir(parents=True, exist_ok=True)
    settings.resolved_upload_dir.mkdir(parents=True, exist_ok=True)

    if not settings.is_gemini_configured:
        warnings.append(
            "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY in .env to enable Gemini answer generation."
        )
    if settings.CHUNK_OVERLAP >= settings.CHUNK_SIZE:
        warnings.append("CHUNK_OVERLAP must be smaller than CHUNK_SIZE.")
    return warnings
