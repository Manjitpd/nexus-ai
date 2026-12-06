import math

import pytest

from app.core.config import get_settings
from app.services.knowledge import embeddings as embedding_module
from app.services.knowledge.embeddings import EmbeddingError, SentenceTransformerEmbedder, validate_embedding


def test_embedding_validation_normalizes_and_rejects_bad_vectors():
    vector = validate_embedding([3.0, 4.0] + [0.0] * 382, dimension=384)
    norm = math.sqrt(sum(value * value for value in vector))
    assert abs(norm - 1.0) < 1e-6
    assert abs(vector[0] - 0.6) < 1e-6

    with pytest.raises(EmbeddingError):
        validate_embedding([1.0, 0.0], dimension=384)
    with pytest.raises(EmbeddingError):
        validate_embedding([0.0] * 384, dimension=384)
    with pytest.raises(EmbeddingError):
        validate_embedding([math.nan] + [0.0] * 383, dimension=384)


def test_embedding_model_is_loaded_once(monkeypatch):
    created: list[str] = []

    class FakeModel:
        def __init__(self, name: str) -> None:
            created.append(name)

        def encode(self, texts, **_kwargs):
            return [[1.0] + [0.0] * 383 for _text in texts]

    monkeypatch.setattr(embedding_module, "_model", None)
    monkeypatch.setattr("sentence_transformers.SentenceTransformer", FakeModel)
    embedder = SentenceTransformerEmbedder()

    first = embedder.embed_documents(["leave policy", "travel policy"])
    second = embedder.embed_query("leave policy")

    assert created == [get_settings().embedding_model]
    assert len(first) == 2
    assert len(first[0]) == 384
    assert abs(math.sqrt(sum(value * value for value in second)) - 1) < 1e-6
    embedding_module._model = None


def test_minilm_generates_normalized_embeddings():
    embedder = SentenceTransformerEmbedder()
    leave, travel = embedder.embed_documents(
        [
            "Earned leave carry forward is capped at 10 days.",
            "The hotel ceiling is Rs 5000 per night.",
        ]
    )
    query = embedder.embed_query("How many earned leave days can be carried forward?")

    assert len(leave) == 384
    assert abs(math.sqrt(sum(value * value for value in leave)) - 1) < 0.01
    leave_score = sum(left * right for left, right in zip(query, leave, strict=True))
    travel_score = sum(left * right for left, right in zip(query, travel, strict=True))
    assert leave_score > travel_score
    assert leave_score > 0.4
