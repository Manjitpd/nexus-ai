import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Conversation, Message


class ConversationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, conversation: Conversation) -> Conversation:
        self.session.add(conversation)
        return conversation

    def get_for_employee(self, conversation_id: uuid.UUID, employee_id: uuid.UUID) -> Conversation | None:
        statement = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.employee_id == employee_id,
        )
        return self.session.scalars(statement).first()

    def list_for_employee(self, employee_id: uuid.UUID) -> list[Conversation]:
        statement = (
            select(Conversation)
            .where(Conversation.employee_id == employee_id)
            .order_by(Conversation.updated_at.desc())
        )
        return list(self.session.scalars(statement))

    def add_message(self, message: Message) -> Message:
        self.session.add(message)
        return message

    def list_messages(self, conversation_id: uuid.UUID, employee_id: uuid.UUID) -> list[Message]:
        statement = (
            select(Message)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(Conversation.id == conversation_id, Conversation.employee_id == employee_id)
            .order_by(Message.created_at)
        )
        return list(self.session.scalars(statement))
