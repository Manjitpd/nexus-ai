import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Ticket
from app.db.models.enums import TicketStatus


class TicketRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, ticket: Ticket) -> Ticket:
        self.session.add(ticket)
        return ticket

    def list_for_employee(
        self,
        employee_id: uuid.UUID,
        statuses: tuple[TicketStatus, ...] | None = None,
    ) -> list[Ticket]:
        statement = select(Ticket).where(Ticket.employee_id == employee_id)
        if statuses:
            statement = statement.where(Ticket.status.in_(statuses))
        statement = statement.order_by(Ticket.created_at.desc())
        return list(self.session.scalars(statement))

    def list_recent(self) -> list[Ticket]:
        statement = select(Ticket).order_by(Ticket.created_at.desc())
        return list(self.session.scalars(statement))
