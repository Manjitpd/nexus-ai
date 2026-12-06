from app.core.config import get_settings
from app.services.knowledge.embeddings import SentenceTransformerEmbedder
from app.services.knowledge.vector_store import ChromaVectorStore

_stores: dict[str, ChromaVectorStore] = {}


def get_vector_store() -> ChromaVectorStore:
    settings = get_settings()
    directory = settings.chroma_path
    directory.mkdir(parents=True, exist_ok=True)
    key = str(directory.resolve())
    store = _stores.get(key)
    if store is None:
        store = ChromaVectorStore(directory, settings.chroma_collection)
        _stores[key] = store
    return store


def get_embedder() -> SentenceTransformerEmbedder:
    return SentenceTransformerEmbedder()
