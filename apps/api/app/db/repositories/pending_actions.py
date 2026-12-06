import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import PendingAction
from app.db.models.enums import PendingActionStatus


class PendingActionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, action: PendingAction) -> PendingAction:
        self.session.add(action)
        return action

    def get_for_employee(self, action_id: uuid.UUID, employee_id: uuid.UUID) -> PendingAction | None:
        statement = select(PendingAction).where(
            PendingAction.id == action_id,
            PendingAction.employee_id == employee_id,
        )
        return self.session.scalar(statement)

    def lock_for_employee(self, action_id: uuid.UUID, employee_id: uuid.UUID) -> PendingAction | None:
        statement = (
            select(PendingAction)
            .where(PendingAction.id == action_id, PendingAction.employee_id == employee_id)
            .with_for_update()
        )
        return self.session.scalars(statement).first()

    def list_for_employee(
        self,
        employee_id: uuid.UUID,
        status: PendingActionStatus | None = None,
    ) -> list[PendingAction]:
        statement = select(PendingAction).where(PendingAction.employee_id == employee_id)
        if status is not None:
            statement = statement.where(PendingAction.status == status)
        statement = statement.order_by(PendingAction.created_at.desc())
        return list(self.session.scalars(statement))
