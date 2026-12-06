import uuid

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models import Employee
from app.db.models.enums import EmployeeRole
from app.db.repositories import (
    ConversationRepository,
    EmployeeRepository,
    LeaveRepository,
    TicketRepository,
)
from app.schemas.auth import (
    ConversationPublic,
    EmployeePublic,
    LeaveBalancePublic,
    LeaveRequestPublic,
    TicketPublic,
)


def list_employees(session: Session) -> list[EmployeePublic]:
    return [EmployeePublic.from_employee(employee) for employee in EmployeeRepository(session).list_active()]


def get_employee_for_actor(session: Session, actor: Employee, employee_id: uuid.UUID) -> EmployeePublic:
    if actor.role != EmployeeRole.ADMIN and actor.id != employee_id:
        raise AppError(403, "forbidden", "You cannot view another employee's profile.")

    employee = EmployeeRepository(session).get(employee_id)
    if employee is None or not employee.is_active:
        raise AppError(404, "employee_not_found", "Employee not found.")
    return EmployeePublic.from_employee(employee)


def leave_balances_for(session: Session, employee_id: uuid.UUID) -> list[LeaveBalancePublic]:
    balances = LeaveRepository(session).list_all_balances(employee_id)
    return [LeaveBalancePublic.model_validate(balance) for balance in balances]


def leave_requests_for(session: Session, employee_id: uuid.UUID) -> list[LeaveRequestPublic]:
    requests = LeaveRepository(session).list_requests(employee_id)
    return [LeaveRequestPublic.model_validate(request) for request in requests]


def tickets_for(session: Session, employee_id: uuid.UUID) -> list[TicketPublic]:
    tickets = TicketRepository(session).list_for_employee(employee_id)
    return [TicketPublic.model_validate(ticket) for ticket in tickets]


def conversations_for(session: Session, employee_id: uuid.UUID) -> list[ConversationPublic]:
    conversations = ConversationRepository(session).list_for_employee(employee_id)
    return [ConversationPublic.model_validate(conversation) for conversation in conversations]
