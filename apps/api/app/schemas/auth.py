import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.db.models.enums import (
    EmployeeRole,
    LeaveStatus,
    LeaveType,
    TicketCategory,
    TicketPriority,
    TicketStatus,
)


class EmployeePublic(BaseModel):
    id: uuid.UUID
    employee_code: str
    full_name: str
    email: str
    department: str
    designation: str
    role: EmployeeRole
    joining_date: date | None = None

    @classmethod
    def from_employee(cls, employee) -> "EmployeePublic":
        return cls(
            id=employee.id,
            employee_code=employee.employee_code,
            full_name=employee.full_name,
            email=employee.email,
            department=employee.department,
            designation=employee.job_title,
            role=employee.role,
            joining_date=employee.joining_date,
        )


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=72)


class DemoLoginRequest(BaseModel):
    employee_code: str = Field(min_length=1, max_length=20)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    employee: EmployeePublic


class DemoEmployeeOption(BaseModel):
    employee_code: str
    full_name: str
    email: str
    department: str
    designation: str
    role: EmployeeRole


class LeaveBalancePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    employee_id: uuid.UUID
    leave_type: LeaveType
    year: int
    allocated_days: Decimal
    used_days: Decimal
    remaining_days: Decimal


class LeaveRequestPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    employee_id: uuid.UUID
    leave_type: LeaveType
    start_date: date
    end_date: date
    days: Decimal
    reason: str
    status: LeaveStatus
    created_at: datetime


class TicketPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    employee_id: uuid.UUID
    category: TicketCategory
    priority: TicketPriority
    subject: str
    description: str
    status: TicketStatus
    created_at: datetime


class ConversationPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    employee_id: uuid.UUID
    title: str
