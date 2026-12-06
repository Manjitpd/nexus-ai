import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import AgentActivityLog, Conversation, Employee, Message
from app.db.models.enums import MessageRole
from app.db.repositories import ActivityLogRepository, ConversationRepository
from app.services.agent.runner import run_turn
from app.services.agent.tools import Retriever


def answer_message(
    session: Session,
    employee: Employee,
    message: str,
    conversation_id: uuid.UUID | None,
    *,
    llm,
    retriever: Retriever,
) -> dict:
    text = message.strip()
    if not text:
        raise AppError(422, "empty_message", "Enter a message.")
    if len(text) > 4000:
        raise AppError(422, "message_too_long", "Message is too long.")

    repository = ConversationRepository(session)
    conversation = _conversation(repository, employee, conversation_id, text)
    repository.add_message(
        Message(
            conversation_id=conversation.id,
            role=MessageRole.USER,
            content=text,
        )
    )
    session.commit()

    history = _history(repository.list_messages(conversation.id, employee.id))
    turn = run_turn(
        history,
        llm=llm,
        session=session,
        employee=employee,
        retriever=retriever,
        conversation_id=conversation.id,
    )
    assistant = repository.add_message(
        Message(
            conversation_id=conversation.id,
            role=MessageRole.ASSISTANT,
            content=turn.answer,
            sources=[
                {
                    "document_name": source["document_name"],
                    "section": source.get("section"),
                    "page_number": source.get("page_number"),
                    "chunk_id": source.get("chunk_id"),
                    "content": source.get("content"),
                }
                for source in turn.sources
            ],
        )
    )
    if turn.pending_action is not None:
        assistant.pending_action_id = uuid.UUID(str(turn.pending_action["id"]))
    session.flush()
    logs = ActivityLogRepository(session)
    recorded = []
    for call in turn.calls:
        entry = AgentActivityLog(
            employee_id=employee.id,
            conversation_id=conversation.id,
            message_id=assistant.id,
            tool_name=call.name[:80],
            tool_input=call.arguments,
            tool_output=call.output,
            status=call.status,
            latency_ms=call.latency_ms,
        )
        logs.add(entry)
        recorded.append((call, entry))
    conversation.updated_at = datetime.now(UTC)
    session.commit()
    session.refresh(assistant)
    for _call, entry in recorded:
        session.refresh(entry)
    return {
        "answer": turn.answer,
        "conversation_id": conversation.id,
        "sources": assistant.sources or [],
        "tool_calls": [
            {
                "name": call.name,
                "arguments": call.arguments,
                "output": call.output,
                "status": call.status.value,
                "created_at": entry.created_at,
            }
            for call, entry in recorded
        ],
        "pending_action": turn.pending_action,
    }


def _conversation(repository: ConversationRepository, employee: Employee, conversation_id, text: str) -> Conversation:
    if conversation_id is None:
        conversation = Conversation(
            id=uuid.uuid4(),
            employee_id=employee.id,
            title=text[:200],
        )
        repository.add(conversation)
        repository.session.flush()
        return conversation
    conversation = repository.get_for_employee(conversation_id, employee.id)
    if conversation is None:
        raise AppError(404, "conversation_not_found", "Conversation not found.")
    return conversation


def _history(messages: list[Message]) -> list[dict[str, str]]:
    limit = max(get_settings().agent_history_messages, 1)
    selected = messages[-limit:]
    history = []
    for message in selected:
        if message.role == MessageRole.USER:
            history.append({"role": "user", "content": message.content})
        elif message.role == MessageRole.ASSISTANT:
            history.append({"role": "assistant", "content": message.content})
    return history
