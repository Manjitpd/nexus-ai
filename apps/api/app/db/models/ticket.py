from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.enums import TicketCategory, TicketPriority, TicketStatus
from app.db.models.types import TimestampMixin, UUIDPrimaryKeyMixin, value_enum


class Ticket(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tickets"
    __table_args__ = (Index("ix_tickets_employee_status", "employee_id", "status"),)

    employee_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
    )
    category: Mapped[TicketCategory] = mapped_column(
        value_enum(TicketCategory, "ticket_category"),
        nullable=False,
        index=True,
    )
    priority: Mapped[TicketPriority] = mapped_column(
        value_enum(TicketPriority, "ticket_priority"),
        nullable=False,
    )
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[TicketStatus] = mapped_column(
        value_enum(TicketStatus, "ticket_status"),
        nullable=False,
        default=TicketStatus.OPEN,
        server_default=text("'open'"),
    )

    employee: Mapped[Employee] = relationship(back_populates="tickets")
