from dataclasses import dataclass
from uuid import UUID

from app.core.config import get_settings
from app.services.knowledge.embeddings import SentenceTransformerEmbedder
from app.services.knowledge.vector_store import ChromaVectorStore


@dataclass(frozen=True)
class RetrievedPassage:
    document_id: str
    document_name: str
    chunk_id: str
    section: str | None
    page_number: int | None
    upload_date: str | None
    content: str
    score: float
    untrusted: bool


def search_knowledge_base(
    query: str,
    *,
    embedder: SentenceTransformerEmbedder,
    store: ChromaVectorStore,
    top_k: int | None = None,
    min_score: float | None = None,
    document_id: UUID | str | None = None,
) -> list[RetrievedPassage]:
    """Return the strongest untrusted source passages for a natural-language query.

    This does not generate an answer. Passages at or below the similarity
    threshold are discarded.
    """
    text = query.strip()
    if not text:
        return []

    settings = get_settings()
    limit = settings.retrieval_top_k if top_k is None else top_k
    threshold = settings.retrieval_min_score if min_score is None else min_score
    if limit < 1:
        return []

    vector = embedder.embed_query(text)
    hits = store.query(
        vector,
        top_k=limit,
        document_id=str(document_id) if document_id is not None else None,
    )
    passages: list[RetrievedPassage] = []
    for hit in hits:
        if hit["score"] < threshold:
            continue
        metadata = hit["metadata"]
        section = metadata.get("section") or None
        upload_date = metadata.get("upload_date") or None
        passages.append(
            RetrievedPassage(
                document_id=str(metadata.get("document_id") or ""),
                document_name=str(metadata.get("document_name") or ""),
                chunk_id=str(metadata.get("chunk_id") or hit["chunk_id"]),
                section=str(section) if section else None,
                page_number=_page_number(metadata.get("page_number")),
                upload_date=str(upload_date) if upload_date else None,
                content=hit["content"],
                score=hit["score"],
                untrusted=bool(metadata.get("untrusted", True)),
            )
        )
    return passages


def _page_number(value: object) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None
