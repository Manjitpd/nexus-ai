from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, String, Text, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.enums import EmailDraftStatus
from app.db.models.types import TimestampMixin, UUIDPrimaryKeyMixin, value_enum


class EmailDraft(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "email_drafts"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    to_email: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    related_leave_request_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("leave_requests.id", ondelete="SET NULL"),
        nullable=True,
    )
    related_ticket_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("tickets.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[EmailDraftStatus] = mapped_column(
        value_enum(EmailDraftStatus, "email_draft_status"),
        nullable=False,
        default=EmailDraftStatus.DRAFT,
        server_default=text("'draft'"),
    )

    employee: Mapped[Employee] = relationship(back_populates="email_drafts")
    leave_request: Mapped[LeaveRequest | None] = relationship()
    ticket: Mapped[Ticket | None] = relationship()
