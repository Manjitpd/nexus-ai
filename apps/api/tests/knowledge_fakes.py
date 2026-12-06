import hashlib
import math
import re

from app.services.knowledge.vector_store import VectorStoreError


def unit_vector(dimension: int = 384, index: int = 0, tilt: float = 0.0) -> list[float]:
    vector = [0.0] * dimension
    vector[index] = 1.0
    if tilt:
        vector[(index + 1) % dimension] = tilt
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector]


class HashEmbedder:
    """Deterministic stand-in for MiniLM. Tests do not download the model."""

    def __init__(self, dimension: int = 384) -> None:
        self.dimension = dimension
        self.document_batches = 0

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.document_batches += 1
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for token in re.findall(r"\w+", text.lower()):
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            slot = int.from_bytes(digest[:2], "big") % self.dimension
            vector[slot] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]


class FailingVectorStore:
    def replace_document(self, *_args, **_kwargs) -> None:
        raise VectorStoreError("down")

    def delete_document(self, *_args, **_kwargs) -> None:
        return None

    def count_document(self, *_args, **_kwargs) -> int:
        return 0

    def query(self, *_args, **_kwargs) -> list:
        return []
