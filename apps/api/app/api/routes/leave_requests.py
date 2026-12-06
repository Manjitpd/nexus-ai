import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_employee, get_db
from app.db.models import Employee
from app.schemas.admin import LeaveRejectionPublic
from app.services.actions import reject_leave_request

router = APIRouter(prefix="/leave-requests")


@router.post("/{request_id}/reject", response_model=LeaveRejectionPublic)
def reject_leave(
    request_id: uuid.UUID,
    actor: Employee = Depends(get_current_employee),
    db: Session = Depends(get_db),
) -> dict:
    return reject_leave_request(db, actor, request_id)
