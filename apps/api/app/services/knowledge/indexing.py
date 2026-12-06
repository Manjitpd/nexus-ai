import hashlib
import logging
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import Document, DocumentChunk
from app.db.models.enums import DocumentStatus
from app.db.repositories import DocumentRepository
from app.services.knowledge.chunking import ChunkDraft, chunk_blocks
from app.services.knowledge.embeddings import EmbeddingError, SentenceTransformerEmbedder
from app.services.knowledge.parsing import (
    DocumentTextError,
    EmptyDocumentError,
    ExtractionError,
    extract_file,
)
from app.services.knowledge.vector_store import ChromaVectorStore, VectorStoreError

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
}

def upload_document(
    session: Session,
    *,
    filename: str,
    content: bytes,
    uploaded_by_id: uuid.UUID,
    title: str | None,
    store: ChromaVectorStore,
    embedder: SentenceTransformerEmbedder,
) -> Document:
    settings = get_settings()
    safe_name = _safe_filename(filename)
    suffix = Path(safe_name).suffix.lower()
    mime_type = ALLOWED_EXTENSIONS.get(suffix)
    if mime_type is None:
        raise AppError(415, "unsupported_file_type", "Upload a PDF, DOCX, TXT, or Markdown file.")
    if len(content) > settings.max_upload_bytes:
        raise AppError(413, "file_too_large", "The file is larger than the upload limit.")

    digest = hashlib.sha256(content).hexdigest()
    repository = DocumentRepository(session)
    if repository.find_active_by_hash(digest) is not None:
        raise AppError(409, "duplicate_document", "This document has already been uploaded.")

    document_id = uuid.uuid4()
    destination = _storage_dir() / f"{document_id}{suffix}"
    destination.write_bytes(content)
    document = Document(
        id=document_id,
        filename=safe_name,
        title=_title(title, safe_name),
        mime_type=mime_type,
        storage_path=str(destination),
        status=DocumentStatus.UPLOADING,
        content_hash=digest,
        uploaded_by_id=uploaded_by_id,
        chunk_count=0,
    )
    repository.add(document)
    session.commit()
    session.refresh(document)
    return index_document(session, document, store=store, embedder=embedder)


def index_document(
    session: Session,
    document: Document,
    *,
    store: ChromaVectorStore,
    embedder: SentenceTransformerEmbedder,
) -> Document:
    """Extract, chunk, embed, and sync PostgreSQL with Chroma.

    An indexed document whose text and vectors already match is left unchanged.
    Any failure removes that document's vectors and chunks and marks it failed.
    """
    settings = get_settings()
    path = Path(document.storage_path)
    try:
        if not path.is_file():
            raise ExtractionError("The stored file is missing.")
        blocks = extract_file(path)
        drafts = chunk_blocks(
            blocks,
            chunk_size_tokens=settings.chunk_size_tokens,
            chunk_overlap_tokens=settings.chunk_overlap_tokens,
        )
        if not drafts:
            raise EmptyDocumentError("Document has no extractable text.")
        if _already_indexed(session, document, drafts, store):
            return document
    except (DocumentTextError, VectorStoreError, EmbeddingError) as exc:
        return _mark_failed(session, document.id, _failure_message(exc), store)

    document.status = DocumentStatus.PROCESSING
    document.error_message = None
    session.commit()

    try:
        vectors = embedder.embed_documents([draft.content for draft in drafts])
        if len(vectors) != len(drafts):
            raise EmbeddingError("Embedding generation failed.")
        chunk_ids = [str(uuid.uuid4()) for _ in drafts]
        upload_date = _iso(document.created_at)
        metadatas = [
            _chroma_metadata(document, draft, chunk_id, upload_date)
            for draft, chunk_id in zip(drafts, chunk_ids, strict=True)
        ]
        store.replace_document(
            str(document.id),
            ids=chunk_ids,
            embeddings=vectors,
            documents=[draft.content for draft in drafts],
            metadatas=metadatas,
        )
        repository = DocumentRepository(session)
        repository.delete_chunks(document.id)
        for draft, chunk_id in zip(drafts, chunk_ids, strict=True):
            repository.add_chunk(
                DocumentChunk(
                    id=uuid.UUID(chunk_id),
                    document_id=document.id,
                    chunk_index=draft.chunk_index,
                    content=draft.content,
                    section=draft.section,
                    page_number=draft.page_number,
                    token_count=draft.token_count,
                    chunk_metadata={
                        "document_name": document.title,
                        "untrusted": True,
                    },
                )
            )
        document.status = DocumentStatus.INDEXED
        document.chunk_count = len(drafts)
        document.error_message = None
        session.commit()
        session.refresh(document)
        return document
    except Exception as exc:
        logger.exception("Document indexing failed for %s", document.id)
        return _mark_failed(session, document.id, _failure_message(exc), store)


def delete_document_everywhere(
    session: Session,
    document: Document,
    *,
    store: ChromaVectorStore,
) -> None:
    store.delete_document(str(document.id))
    DocumentRepository(session).delete(document)
    session.commit()
    _unlink_stored_file(Path(document.storage_path))


def _already_indexed(
    session: Session,
    document: Document,
    drafts: list[ChunkDraft],
    store: ChromaVectorStore,
) -> bool:
    if document.status not in {DocumentStatus.INDEXED, DocumentStatus.READY}:
        return False
    existing = DocumentRepository(session).list_chunks(document.id)
    if [chunk.content for chunk in existing] != [draft.content for draft in drafts]:
        return False
    return store.count_document(str(document.id)) == len(drafts)


def _mark_failed(
    session: Session,
    document_id: uuid.UUID,
    message: str,
    store: ChromaVectorStore,
) -> Document:
    session.rollback()
    repository = DocumentRepository(session)
    document = repository.get(document_id)
    if document is None:
        raise AppError(500, "indexing_failed", "Document indexing failed.")
    repository.delete_chunks(document.id)
    document.status = DocumentStatus.FAILED
    document.chunk_count = 0
    document.error_message = message[:1000]
    session.commit()
    try:
        store.delete_document(str(document.id))
    except VectorStoreError:
        logger.exception("Vector cleanup failed for %s", document.id)
    session.refresh(document)
    return document


def _failure_message(exc: Exception) -> str:
    if isinstance(exc, EmptyDocumentError):
        return "Document has no extractable text."
    if isinstance(exc, ExtractionError):
        return str(exc) or "The document could not be read."
    if isinstance(exc, EmbeddingError):
        return "Embedding generation failed."
    if isinstance(exc, VectorStoreError):
        return "The vector store could not save this document."
    return "Document indexing failed."


def _chroma_metadata(document: Document, draft: ChunkDraft, chunk_id: str, upload_date: str) -> dict:
    return {
        "document_id": str(document.id),
        "document_name": document.title,
        "chunk_id": chunk_id,
        "section": draft.section or "",
        "page_number": draft.page_number if draft.page_number is not None else -1,
        "upload_date": upload_date,
        "untrusted": True,
    }


def _storage_dir() -> Path:
    path = get_settings().document_storage_path
    path.mkdir(parents=True, exist_ok=True)
    return path


def _unlink_stored_file(path: Path) -> None:
    try:
        resolved = path.resolve()
        root = _storage_dir().resolve()
    except OSError:
        return
    if root != resolved and root not in resolved.parents:
        return
    resolved.unlink(missing_ok=True)


def _safe_filename(filename: str) -> str:
    base = Path(filename or "").name.strip()
    if not base or base in {".", ".."}:
        raise AppError(400, "invalid_filename", "Choose a file name.")
    if len(base) > 255:
        raise AppError(400, "invalid_filename", "File name is too long.")
    return base


def _title(title: str | None, filename: str) -> str:
    value = (title or Path(filename).stem).strip() or Path(filename).stem
    if len(value) > 255:
        raise AppError(400, "invalid_title", "The document title is too long.")
    return value


def _iso(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.isoformat()
