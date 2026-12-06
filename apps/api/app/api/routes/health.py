from fastapi import APIRouter, Response

from app.schemas.health import HealthResponse
from app.services.health import check_health

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health(response: Response) -> HealthResponse:
    result = check_health()
    if result.status != "ok":
        response.status_code = 503
    return result
