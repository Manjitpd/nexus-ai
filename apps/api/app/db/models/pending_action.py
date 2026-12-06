from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.enums import PendingActionStatus, PendingActionType
from app.db.models.types import TimestampMixin, UUIDPrimaryKeyMixin, value_enum


class PendingAction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pending_actions"
    __table_args__ = (Index("ix_pending_actions_employee_status", "employee_id", "status"),)

    employee_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=True,
    )
    action_type: Mapped[PendingActionType] = mapped_column(
        value_enum(PendingActionType, "pending_action_type"),
        nullable=False,
    )
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[PendingActionStatus] = mapped_column(
        value_enum(PendingActionStatus, "pending_action_status"),
        nullable=False,
        index=True,
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    employee: Mapped[Employee] = relationship(back_populates="pending_actions")
    conversation: Mapped[Conversation | None] = relationship(back_populates="pending_actions")
    messages: Mapped[list[Message]] = relationship(back_populates="pending_action")
