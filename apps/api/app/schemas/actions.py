import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class PendingActionPublic(BaseModel):
    id: uuid.UUID
    action_type: str
    status: str
    summary: str
    payload: dict[str, Any]
    expires_at: datetime | None = None
    confirmed_at: datetime | None = None


class ActionResultPublic(BaseModel):
    kind: str
    id: str
    message: str
    email_draft_id: str | None = None


class ConfirmResponse(BaseModel):
    action: PendingActionPublic
    result: ActionResultPublic
