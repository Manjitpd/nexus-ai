import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import EmailDraft


class EmailDraftRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, draft: EmailDraft) -> EmailDraft:
        self.session.add(draft)
        return draft

    def list_for_employee(self, employee_id: uuid.UUID) -> list[EmailDraft]:
        statement = (
            select(EmailDraft)
            .where(EmailDraft.employee_id == employee_id)
            .order_by(EmailDraft.created_at.desc())
        )
        return list(self.session.scalars(statement))
