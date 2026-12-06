import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Document, DocumentChunk
from app.db.models.enums import DocumentStatus

ACTIVE_DOCUMENT_STATUSES = (
    DocumentStatus.UPLOADING,
    DocumentStatus.PROCESSING,
    DocumentStatus.INDEXED,
    DocumentStatus.READY,
)


class DocumentRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, document: Document) -> Document:
        self.session.add(document)
        return document

    def get(self, document_id: uuid.UUID) -> Document | None:
        return self.session.get(Document, document_id)

    def list_all(self) -> list[Document]:
        return list(self.session.scalars(select(Document).order_by(Document.created_at.desc())))

    def find_active_by_hash(self, content_hash: str) -> Document | None:
        statement = select(Document).where(
            Document.content_hash == content_hash,
            Document.status.in_(ACTIVE_DOCUMENT_STATUSES),
        )
        return self.session.scalars(statement).first()

    def add_chunk(self, chunk: DocumentChunk) -> DocumentChunk:
        self.session.add(chunk)
        return chunk

    def list_chunks(self, document_id: uuid.UUID) -> list[DocumentChunk]:
        statement = (
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        )
        return list(self.session.scalars(statement))

    def delete_chunks(self, document_id: uuid.UUID) -> None:
        self.session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))

    def delete(self, document: Document) -> None:
        self.session.delete(document)
