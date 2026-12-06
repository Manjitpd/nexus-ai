from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Employee
from app.db.repositories import ActivityLogRepository, LeaveRepository, TicketRepository
from app.schemas.admin import ActivityLogPublic, AdminLeaveRequestPublic, AdminTicketPublic
from app.schemas.auth import LeaveRequestPublic, TicketPublic


def list_leave_requests(session: Session) -> list[AdminLeaveRequestPublic]:
    requests = LeaveRepository(session).list_recent_requests()
    names = _names(session)
    return [
        AdminLeaveRequestPublic(
            **LeaveRequestPublic.model_validate(request).model_dump(),
            employee_name=names.get(request.employee_id, ""),
        )
        for request in requests
    ]


def list_tickets(session: Session) -> list[AdminTicketPublic]:
    tickets = TicketRepository(session).list_recent()
    names = _names(session)
    return [
        AdminTicketPublic(
            **TicketPublic.model_validate(ticket).model_dump(),
            employee_name=names.get(ticket.employee_id, ""),
        )
        for ticket in tickets
    ]


def list_activity(session: Session) -> list[ActivityLogPublic]:
    names = _names(session)
    return [
        ActivityLogPublic(
            id=entry.id,
            employee_id=entry.employee_id,
            employee_name=names.get(entry.employee_id, ""),
            conversation_id=entry.conversation_id,
            tool_name=entry.tool_name,
            tool_input=entry.tool_input or {},
            tool_output=entry.tool_output,
            status=entry.status.value,
            created_at=entry.created_at,
        )
        for entry in ActivityLogRepository(session).list_recent()
    ]


def _names(session: Session) -> dict:
    return {employee.id: employee.full_name for employee in session.scalars(select(Employee))}
