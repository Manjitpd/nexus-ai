import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.db.models.enums import LeaveStatus
from app.schemas.auth import LeaveRequestPublic, TicketPublic


class AdminLeaveRequestPublic(LeaveRequestPublic):
    employee_name: str


class AdminTicketPublic(TicketPublic):
    employee_name: str


class ActivityLogPublic(BaseModel):
    id: uuid.UUID
    employee_id: uuid.UUID
    employee_name: str
    conversation_id: uuid.UUID | None
    tool_name: str
    tool_input: dict[str, Any]
    tool_output: dict[str, Any] | None
    status: str
    created_at: datetime


class LeaveRejectionPublic(BaseModel):
    id: uuid.UUID
    status: LeaveStatus
    balance_restored: bool
