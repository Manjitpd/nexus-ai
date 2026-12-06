from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# apps/api/app/core/config.py -> repository root
ROOT_DIR = Path(__file__).resolve().parents[4]
ROOT_ENV = ROOT_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT_ENV),) if ROOT_ENV.is_file() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI Knowledge Assistant"
    app_env: str = "development"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000"

    database_url: str = "postgresql+psycopg://postgres:replace-with-your-local-password@localhost:5432/nexus"

    jwt_secret: str = "replace-with-a-random-string-at-least-32-bytes"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480
    demo_login_enabled: bool = True

    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_timeout_seconds: float = 30.0
    agent_max_tool_rounds: int = 4
    agent_history_messages: int = 12
    pending_action_minutes: int = 30

    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimension: int = 384

    chunk_size_tokens: int = 500
    chunk_overlap_tokens: int = 80
    retrieval_top_k: int = 5
    retrieval_min_score: float = 0.42

    # Empty paths use <repo>/storage/documents and <repo>/.chroma.
    document_storage_dir: str = ""
    chroma_persist_dir: str = ""
    chroma_collection: str = "company_knowledge"
    max_upload_bytes: int = 10_485_760

    @property
    def document_storage_path(self) -> Path:
        if self.document_storage_dir.strip():
            return Path(self.document_storage_dir)
        return ROOT_DIR / "storage" / "documents"

    @property
    def chroma_path(self) -> Path:
        if self.chroma_persist_dir.strip():
            return Path(self.chroma_persist_dir)
        return ROOT_DIR / ".chroma"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
