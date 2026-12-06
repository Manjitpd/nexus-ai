from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, String, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.enums import EmployeeRole
from app.db.models.types import TimestampMixin, UUIDPrimaryKeyMixin, value_enum


class Employee(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "employees"

    employee_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[EmployeeRole] = mapped_column(value_enum(EmployeeRole, "employee_role"), nullable=False)
    department: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    job_title: Mapped[str] = mapped_column(String(120), nullable=False)
    joining_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    manager_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))

    manager: Mapped[Employee | None] = relationship(
        remote_side="Employee.id",
        foreign_keys=[manager_id],
        back_populates="direct_reports",
    )
    direct_reports: Mapped[list[Employee]] = relationship(
        foreign_keys=[manager_id],
        back_populates="manager",
    )
    leave_balances: Mapped[list[LeaveBalance]] = relationship(
        back_populates="employee",
        cascade="all, delete-orphan",
    )
    leave_requests: Mapped[list[LeaveRequest]] = relationship(
        back_populates="employee",
        cascade="all, delete-orphan",
        foreign_keys="LeaveRequest.employee_id",
    )
    tickets: Mapped[list[Ticket]] = relationship(back_populates="employee", cascade="all, delete-orphan")
    email_drafts: Mapped[list[EmailDraft]] = relationship(back_populates="employee", cascade="all, delete-orphan")
    conversations: Mapped[list[Conversation]] = relationship(
        back_populates="employee",
        cascade="all, delete-orphan",
    )
    pending_actions: Mapped[list[PendingAction]] = relationship(
        back_populates="employee",
        cascade="all, delete-orphan",
    )
    activity_logs: Mapped[list[AgentActivityLog]] = relationship(
        back_populates="employee",
        cascade="all, delete-orphan",
    )
