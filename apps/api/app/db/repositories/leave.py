import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import LeaveBalance, LeaveRequest
from app.db.models.enums import LeaveType


class LeaveRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add_balance(self, balance: LeaveBalance) -> LeaveBalance:
        self.session.add(balance)
        return balance

    def list_all_balances(self, employee_id: uuid.UUID) -> list[LeaveBalance]:
        statement = (
            select(LeaveBalance)
            .where(LeaveBalance.employee_id == employee_id)
            .order_by(LeaveBalance.year, LeaveBalance.leave_type)
        )
        return list(self.session.scalars(statement))

    def list_balances(self, employee_id: uuid.UUID, year: int) -> list[LeaveBalance]:
        statement = (
            select(LeaveBalance)
            .where(LeaveBalance.employee_id == employee_id, LeaveBalance.year == year)
            .order_by(LeaveBalance.leave_type)
        )
        return list(self.session.scalars(statement))

    def add_request(self, request: LeaveRequest) -> LeaveRequest:
        self.session.add(request)
        return request

    def list_requests(self, employee_id: uuid.UUID) -> list[LeaveRequest]:
        statement = (
            select(LeaveRequest)
            .where(LeaveRequest.employee_id == employee_id)
            .order_by(LeaveRequest.start_date.desc())
        )
        return list(self.session.scalars(statement))

    def list_recent_requests(self) -> list[LeaveRequest]:
        statement = select(LeaveRequest).order_by(LeaveRequest.created_at.desc())
        return list(self.session.scalars(statement))

    def lock_balance(self, employee_id: uuid.UUID, leave_type: LeaveType, year: int) -> LeaveBalance | None:
        statement = (
            select(LeaveBalance)
            .where(
                LeaveBalance.employee_id == employee_id,
                LeaveBalance.leave_type == leave_type,
                LeaveBalance.year == year,
            )
            .with_for_update()
        )
        return self.session.scalars(statement).first()
