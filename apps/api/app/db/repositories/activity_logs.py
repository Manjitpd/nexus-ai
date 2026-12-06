import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AgentActivityLog


class ActivityLogRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, entry: AgentActivityLog) -> AgentActivityLog:
        self.session.add(entry)
        return entry

    def list_recent(self) -> list[AgentActivityLog]:
        statement = select(AgentActivityLog).order_by(AgentActivityLog.created_at.desc())
        return list(self.session.scalars(statement))

    def list_for_employee(self, employee_id: uuid.UUID, limit: int = 100) -> list[AgentActivityLog]:
        statement = (
            select(AgentActivityLog)
            .where(AgentActivityLog.employee_id == employee_id)
            .order_by(AgentActivityLog.created_at.desc())
            .limit(limit)
        )
        return list(self.session.scalars(statement))
