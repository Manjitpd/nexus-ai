from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Numeric, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import DATERANGE, UUID as PGUUID
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.schema import Computed

from app.db.base import Base
from app.db.models.enums import LeaveStatus, LeaveType
from app.db.models.types import TimestampMixin, UUIDPrimaryKeyMixin, value_enum

LEAVE_TYPE = value_enum(LeaveType, "leave_type")
LEAVE_STATUS = value_enum(LeaveStatus, "leave_status")


class LeaveBalance(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "leave_balances"
    __table_args__ = (
        UniqueConstraint("employee_id", "leave_type", "year", name="uq_leave_balances_employee_type_year"),
        CheckConstraint(
            "allocated_days >= 0 AND used_days >= 0 AND remaining_days >= 0",
            name="ck_leave_balances_non_negative",
        ),
        CheckConstraint(
            "remaining_days = allocated_days - used_days",
            name="ck_leave_balances_remaining",
        ),
    )

    employee_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
    )
    leave_type: Mapped[LeaveType] = mapped_column(LEAVE_TYPE, nullable=False)
    year: Mapped[int] = mapped_column(nullable=False)
    allocated_days: Mapped[Decimal] = mapped_column(Numeric(5, 1), nullable=False)
    used_days: Mapped[Decimal] = mapped_column(Numeric(5, 1), nullable=False)
    remaining_days: Mapped[Decimal] = mapped_column(Numeric(5, 1), nullable=False)

    employee: Mapped[Employee] = relationship(back_populates="leave_balances")


class LeaveRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "leave_requests"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_leave_requests_dates"),
        CheckConstraint("days > 0", name="ck_leave_requests_days"),
        Index("ix_leave_requests_employee_status", "employee_id", "status"),
        ExcludeConstraint(
            ("employee_id", "="),
            ("period", "&&"),
            where=text("status IN ('pending', 'approved')"),
            using="gist",
            name="ex_leave_requests_no_overlap",
        ),
    )

    employee_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
    )
    manager_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="SET NULL"),
        nullable=True,
    )
    leave_type: Mapped[LeaveType] = mapped_column(LEAVE_TYPE, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    period: Mapped[object] = mapped_column(
        DATERANGE(),
        Computed("daterange(start_date, end_date, '[]')", persisted=True),
    )
    days: Mapped[Decimal] = mapped_column(Numeric(5, 1), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    medical_certificate: Mapped[str | None] = mapped_column(Text, nullable=True)
    balance_adjusted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    status: Mapped[LeaveStatus] = mapped_column(
        LEAVE_STATUS,
        nullable=False,
        default=LeaveStatus.PENDING,
        server_default=text("'pending'"),
    )

    employee: Mapped[Employee] = relationship(
        back_populates="leave_requests",
        foreign_keys=[employee_id],
    )
    manager: Mapped[Employee | None] = relationship(foreign_keys=[manager_id])
