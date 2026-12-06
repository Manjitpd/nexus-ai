import os
from pathlib import Path
from typing import Any


class VectorStoreError(Exception):
    """Chroma could not complete a read or write."""


def similarity_from_distance(distance: float) -> float:
    """Chroma cosine distance is 1 minus cosine similarity for normalized vectors."""
    score = 1.0 - float(distance)
    if score < 0:
        return 0.0
    if score > 1:
        return 1.0
    return score


class ChromaVectorStore:
    def __init__(self, persist_dir: Path, collection_name: str = "company_knowledge") -> None:
        os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
        persist_dir.mkdir(parents=True, exist_ok=True)
        try:
            import chromadb

            self._client = chromadb.PersistentClient(path=str(persist_dir))
            self._collection = self._client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        except Exception as exc:
            raise VectorStoreError("The vector store is unavailable.") from exc

    def upsert(
        self,
        *,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        if not ids:
            return
        try:
            self._collection.upsert(
                ids=ids,
                embeddings=embeddings,
                documents=documents,
                metadatas=metadatas,
            )
        except Exception as exc:
            raise VectorStoreError("The vector store could not save this document.") from exc

    def replace_document(
        self,
        document_id: str,
        *,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        self.delete_document(document_id)
        self.upsert(ids=ids, embeddings=embeddings, documents=documents, metadatas=metadatas)

    def delete_document(self, document_id: str) -> None:
        try:
            self._collection.delete(where={"document_id": document_id})
        except Exception as exc:
            message = str(exc).lower()
            if "not found" in message or "no ids" in message or "does not exist" in message:
                return
            raise VectorStoreError("The vector store could not delete this document.") from exc

    def count_document(self, document_id: str) -> int:
        try:
            result = self._collection.get(where={"document_id": document_id}, include=["metadatas"])
        except Exception as exc:
            raise VectorStoreError("The vector store could not be read.") from exc
        return len(result.get("ids") or [])

    def query(
        self,
        embedding: list[float],
        *,
        top_k: int,
        document_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if top_k < 1:
            return []
        try:
            if self._collection.count() == 0:
                return []
            arguments: dict[str, Any] = {
                "query_embeddings": [embedding],
                "n_results": top_k,
                "include": ["documents", "metadatas", "distances"],
            }
            if document_id is not None:
                arguments["where"] = {"document_id": document_id}
            result = self._collection.query(**arguments)
        except Exception as exc:
            message = str(exc).lower()
            if "no results" in message or "not found" in message or "0 results" in message:
                return []
            raise VectorStoreError("The vector store could not be searched.") from exc

        ids = (result.get("ids") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        hits: list[dict[str, Any]] = []
        for index, chunk_id in enumerate(ids):
            metadata = metadatas[index] if index < len(metadatas) and metadatas[index] else {}
            distance = distances[index] if index < len(distances) else 1.0
            content = documents[index] if index < len(documents) and documents[index] else ""
            hits.append(
                {
                    "chunk_id": str(chunk_id),
                    "content": content,
                    "metadata": metadata,
                    "score": similarity_from_distance(distance),
                }
            )
        return hits
