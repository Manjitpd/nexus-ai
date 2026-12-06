import logging
from typing import Literal

from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import engine
from app.schemas.health import HealthResponse

logger = logging.getLogger(__name__)

DatabaseState = Literal["ok", "error"]
VectorState = Literal["ok", "missing", "error"]


def ensure_vector_extension() -> None:
    """Enable pgvector only when the server already ships the extension."""
    try:
        with engine.begin() as connection:
            available = connection.execute(
                text("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")
            ).first()
            if available is None:
                return
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    except Exception as exc:
        logger.warning("Could not enable pgvector: %s", type(exc).__name__)


def check_database() -> tuple[DatabaseState, VectorState]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            installed = connection.execute(
                text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
            ).first()
        vector_state: VectorState = "ok" if installed else "missing"
        return "ok", vector_state
    except Exception as exc:
        logger.warning("Database health check failed: %s", type(exc).__name__)
        return "error", "error"


def check_health() -> HealthResponse:
    settings = get_settings()
    database, vector_extension = check_database()
    status = "ok" if database == "ok" else "degraded"
    return HealthResponse(
        status=status,
        app=settings.app_name,
        environment=settings.app_env,
        database=database,
        vector_extension=vector_extension,
    )
