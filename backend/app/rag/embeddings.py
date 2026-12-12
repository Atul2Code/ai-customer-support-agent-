import logging
from functools import lru_cache
from typing import List
from sentence_transformers import SentenceTransformer

from app.core.config import settings

logger = logging.getLogger(__name__)


class EmbeddingError(Exception):
    """Raised when embedding generation fails."""


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    """Load and cache the local SentenceTransformer embedding model."""
    try:
        logger.info("Loading embedding model '%s'...", settings.EMBEDDING_MODEL)
        return SentenceTransformer(settings.EMBEDDING_MODEL)
    except Exception as exc:
        logger.exception("Failed to load embedding model")
        raise EmbeddingError(
            f"Unable to load embedding model '{settings.EMBEDDING_MODEL}'."
        ) from exc


def embed_texts(texts: List[str]) -> List[List[float]]:
    """Generate L2-normalized dense embeddings for a list of strings."""
    if not texts:
        return []
    try:
        model = get_embedding_model()
        vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return vectors.tolist()
    except EmbeddingError:
        raise
    except Exception as exc:
        logger.exception("Failed generating embeddings")
        raise EmbeddingError("Failed to generate text embeddings.") from exc


def embed_query(query: str) -> List[float]:
    """Generate a single normalized embedding for a query string."""
    embeddings = embed_texts([query])
    if not embeddings:
        raise EmbeddingError("Failed to generate query embedding.")
    return embeddings[0]
