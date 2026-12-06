from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.db.models import Employee
from app.schemas.admin import ActivityLogPublic, AdminLeaveRequestPublic, AdminTicketPublic
from app.services.admin import list_activity, list_leave_requests, list_tickets

router = APIRouter(prefix="/admin")


@router.get("/leave-requests", response_model=list[AdminLeaveRequestPublic])
def admin_leave_requests(
    _: Employee = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[AdminLeaveRequestPublic]:
    return list_leave_requests(db)


@router.get("/tickets", response_model=list[AdminTicketPublic])
def admin_tickets(
    _: Employee = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[AdminTicketPublic]:
    return list_tickets(db)


@router.get("/activity", response_model=list[ActivityLogPublic])
def admin_activity(
    _: Employee = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[ActivityLogPublic]:
    return list_activity(db)
