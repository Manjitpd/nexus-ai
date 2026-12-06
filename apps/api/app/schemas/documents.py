import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.db.models import Document, DocumentChunk
from app.db.models.enums import DocumentStatus


class ChunkPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    chunk_index: int
    content: str
    section: str | None
    page_number: int | None
    token_count: int


class DocumentPublic(BaseModel):
    id: uuid.UUID
    filename: str
    title: str
    mime_type: str
    status: DocumentStatus
    chunk_count: int
    error_message: str | None
    created_at: datetime
    uploaded_by_id: uuid.UUID | None


class DocumentDetail(DocumentPublic):
    chunks: list[ChunkPublic]


def document_public(document: Document) -> DocumentPublic:
    return DocumentPublic(
        id=document.id,
        filename=document.filename,
        title=document.title,
        mime_type=document.mime_type,
        status=document.status,
        chunk_count=document.chunk_count,
        error_message=document.error_message,
        created_at=document.created_at,
        uploaded_by_id=document.uploaded_by_id,
    )


def document_detail(document: Document, chunks: list[DocumentChunk]) -> DocumentDetail:
    summary = document_public(document)
    return DocumentDetail(
        **summary.model_dump(),
        chunks=[ChunkPublic.model_validate(chunk) for chunk in chunks],
    )
