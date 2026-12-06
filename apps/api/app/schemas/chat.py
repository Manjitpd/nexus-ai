import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: uuid.UUID | None = None


class SourceCitation(BaseModel):
    document_name: str
    section: str | None = None
    page_number: int | None = None
    chunk_id: str | None = None
    content: str | None = None


class ToolCallPublic(BaseModel):
    name: str
    arguments: dict[str, Any]
    output: dict[str, Any] | None = None
    status: str | None = None
    created_at: datetime | None = None


class ChatResponse(BaseModel):
    answer: str
    conversation_id: uuid.UUID
    sources: list[SourceCitation]
    tool_calls: list[ToolCallPublic]
    pending_action: dict[str, Any] | None = None
