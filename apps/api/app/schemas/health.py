from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    app: str
    environment: str
    database: Literal["ok", "error"]
    vector_extension: Literal["ok", "missing", "error"]
