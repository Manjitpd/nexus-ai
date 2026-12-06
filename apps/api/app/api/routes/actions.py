import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_employee, get_db
from app.db.models import Employee
from app.schemas.actions import ConfirmResponse, PendingActionPublic
from app.services.actions import cancel_action, confirm_action, list_pending

router = APIRouter(prefix="/actions")


@router.get("/pending", response_model=list[PendingActionPublic])
def pending_actions(
    employee: Employee = Depends(get_current_employee),
    db: Session = Depends(get_db),
) -> list[dict]:
    return list_pending(db, employee)


@router.post("/{action_id}/confirm", response_model=ConfirmResponse)
def confirm(
    action_id: uuid.UUID,
    employee: Employee = Depends(get_current_employee),
    db: Session = Depends(get_db),
) -> dict:
    return confirm_action(db, employee, action_id)


@router.post("/{action_id}/cancel", response_model=PendingActionPublic)
def cancel(
    action_id: uuid.UUID,
    employee: Employee = Depends(get_current_employee),
    db: Session = Depends(get_db),
) -> dict:
    return cancel_action(db, employee, action_id)
