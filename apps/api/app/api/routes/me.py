import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import actor_employee_id, get_db
from app.schemas.auth import ConversationPublic, LeaveBalancePublic, LeaveRequestPublic, TicketPublic
from app.services.employees import conversations_for, leave_balances_for, leave_requests_for, tickets_for

router = APIRouter(prefix="/me")


@router.get("/leave-balances", response_model=list[LeaveBalancePublic])
def my_leave_balances(
    current_employee_id: uuid.UUID = Depends(actor_employee_id),
    db: Session = Depends(get_db),
) -> list[LeaveBalancePublic]:
    return leave_balances_for(db, current_employee_id)


@router.get("/leave-requests", response_model=list[LeaveRequestPublic])
def my_leave_requests(
    current_employee_id: uuid.UUID = Depends(actor_employee_id),
    db: Session = Depends(get_db),
) -> list[LeaveRequestPublic]:
    return leave_requests_for(db, current_employee_id)


@router.get("/tickets", response_model=list[TicketPublic])
def my_tickets(
    current_employee_id: uuid.UUID = Depends(actor_employee_id),
    db: Session = Depends(get_db),
) -> list[TicketPublic]:
    return tickets_for(db, current_employee_id)


@router.get("/conversations", response_model=list[ConversationPublic])
def my_conversations(
    current_employee_id: uuid.UUID = Depends(actor_employee_id),
    db: Session = Depends(get_db),
) -> list[ConversationPublic]:
    return conversations_for(db, current_employee_id)
