from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.enums import ActivityStatus
from app.db.models.types import CreatedAtMixin, UUIDPrimaryKeyMixin, value_enum


class AgentActivityLog(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "agent_activity_logs"
    __table_args__ = (Index("ix_agent_activity_employee_created", "employee_id", "created_at"),)

    employee_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    tool_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    tool_input: Mapped[dict] = mapped_column(JSONB, nullable=False)
    tool_output: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[ActivityStatus] = mapped_column(
        value_enum(ActivityStatus, "activity_status"),
        nullable=False,
    )
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    employee: Mapped[Employee] = relationship(back_populates="activity_logs")
    conversation: Mapped[Conversation | None] = relationship()
    message: Mapped[Message | None] = relationship()
