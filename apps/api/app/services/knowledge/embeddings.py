import math
import threading
from collections.abc import Sequence

from app.core.config import get_settings

_model = None
_model_lock = threading.Lock()


class EmbeddingError(Exception):
    """The embedding model could not produce a usable vector."""


def validate_embedding(values: Sequence[float], *, dimension: int) -> list[float]:
    vector = [float(value) for value in values]
    if len(vector) != dimension:
        raise EmbeddingError(f"Expected {dimension} dimensions and received {len(vector)}.")
    if not all(math.isfinite(value) for value in vector):
        raise EmbeddingError("Embedding values must be finite numbers.")
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        raise EmbeddingError("Embedding vector has zero length.")
    if abs(norm - 1.0) > 0.01:
        vector = [value / norm for value in vector]
    return vector


class SentenceTransformerEmbedder:
    """Loads all-MiniLM-L6-v2 once and embeds documents in batches."""

    def __init__(self, batch_size: int = 32) -> None:
        self.batch_size = batch_size

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return self._encode(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._encode([text])[0]

    def _encode(self, texts: list[str]) -> list[list[float]]:
        settings = get_settings()
        try:
            matrix = _get_model().encode(
                texts,
                batch_size=self.batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
        except Exception as exc:
            raise EmbeddingError("Embedding generation failed.") from exc

        vectors: list[list[float]] = []
        for row in matrix:
            try:
                values = row.tolist()
            except AttributeError:
                values = list(row)
            vectors.append(validate_embedding(values, dimension=settings.embedding_dimension))
        return vectors


def _get_model():
    global _model
    if _model is not None:
        return _model
    with _model_lock:
        if _model is None:
            from sentence_transformers import SentenceTransformer

            _model = SentenceTransformer(get_settings().embedding_model)
        return _model
