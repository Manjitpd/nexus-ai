import uuid

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import Employee
from app.db.repositories import DocumentRepository
from app.schemas.documents import DocumentDetail, DocumentPublic, document_detail, document_public
from app.services.knowledge.embeddings import SentenceTransformerEmbedder
from app.services.knowledge.indexing import delete_document_everywhere, index_document, upload_document
from app.services.knowledge.runtime import get_embedder, get_vector_store
from app.services.knowledge.vector_store import ChromaVectorStore

router = APIRouter(prefix="/documents")


@router.post("", response_model=DocumentDetail, status_code=201)
def create_document(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    admin: Employee = Depends(require_admin),
    db: Session = Depends(get_db),
    store: ChromaVectorStore = Depends(get_vector_store),
    embedder: SentenceTransformerEmbedder = Depends(get_embedder),
) -> DocumentDetail:
    content = file.file.read(get_settings().max_upload_bytes + 1)
    document = upload_document(
        db,
        filename=file.filename or "",
        content=content,
        uploaded_by_id=admin.id,
        title=title,
        store=store,
        embedder=embedder,
    )
    chunks = DocumentRepository(db).list_chunks(document.id)
    return document_detail(document, chunks)


@router.get("", response_model=list[DocumentPublic])
def list_documents(
    _: Employee = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[DocumentPublic]:
    return [document_public(document) for document in DocumentRepository(db).list_all()]


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(
    document_id: uuid.UUID,
    _: Employee = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DocumentDetail:
    document = _require_document(db, document_id)
    return document_detail(document, DocumentRepository(db).list_chunks(document.id))


@router.delete("/{document_id}", status_code=204)
def delete_document(
    document_id: uuid.UUID,
    _: Employee = Depends(require_admin),
    db: Session = Depends(get_db),
    store: ChromaVectorStore = Depends(get_vector_store),
) -> None:
    document = _require_document(db, document_id)
    delete_document_everywhere(db, document, store=store)


@router.post("/{document_id}/reindex", response_model=DocumentDetail)
def reindex_document(
    document_id: uuid.UUID,
    _: Employee = Depends(require_admin),
    db: Session = Depends(get_db),
    store: ChromaVectorStore = Depends(get_vector_store),
    embedder: SentenceTransformerEmbedder = Depends(get_embedder),
) -> DocumentDetail:
    document = _require_document(db, document_id)
    document = index_document(db, document, store=store, embedder=embedder)
    return document_detail(document, DocumentRepository(db).list_chunks(document.id))


def _require_document(db: Session, document_id: uuid.UUID):
    document = DocumentRepository(db).get(document_id)
    if document is None:
        raise AppError(404, "document_not_found", "Document not found.")
    return document
