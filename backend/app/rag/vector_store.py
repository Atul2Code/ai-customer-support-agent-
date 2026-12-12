import logging
from dataclasses import dataclass
from typing import List, Optional
import chromadb
from chromadb.api.models.Collection import Collection

from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class RetrievedChunk:
    document_id: int
    filename: str
    chunk_index: int
    text: str
    distance: float
    similarity_score: float


class VectorStoreError(Exception):
    """Raised when ChromaDB operations fail."""


class ChromaVectorStore:
    """Persistent ChromaDB wrapper using cosine distance converted to similarity scores."""

    def __init__(self, persist_dir: Optional[str] = None, collection_name: Optional[str] = None):
        self._persist_dir = persist_dir or str(settings.resolved_chroma_dir)
        self._collection_name = collection_name or settings.CHROMA_COLLECTION_NAME
        self._client: Optional[chromadb.PersistentClient] = None
        self._collection: Optional[Collection] = None

    def _get_collection(self) -> Collection:
        if self._collection is None:
            try:
                self._client = chromadb.PersistentClient(path=self._persist_dir)
                self._collection = self._client.get_or_create_collection(
                    name=self._collection_name,
                    metadata={"hnsw:space": "cosine"},
                )
            except Exception as exc:
                logger.exception("Failed initializing ChromaDB collection")
                raise VectorStoreError("Failed to initialize vector database.") from exc
        return self._collection

    def add_document_chunks(
        self,
        document_id: int,
        filename: str,
        file_type: str,
        chunks: List[str],
        embeddings: List[List[float]],
    ) -> None:
        if not chunks:
            return
        collection = self._get_collection()
        ids = [f"doc_{document_id}_chunk_{idx}" for idx in range(len(chunks))]
        metadatas = [
            {
                "document_id": document_id,
                "filename": filename,
                "file_type": file_type,
                "chunk_index": idx,
                "source": filename,
            }
            for idx in range(len(chunks))
        ]
        try:
            collection.upsert(
                ids=ids,
                documents=chunks,
                embeddings=embeddings,
                metadatas=metadatas,
            )
        except Exception as exc:
            logger.exception("Failed storing chunks in ChromaDB")
            raise VectorStoreError("Failed to store document chunks in vector store.") from exc

    def delete_document_chunks(self, document_id: int) -> None:
        try:
            collection = self._get_collection()
            collection.delete(where={"document_id": document_id})
        except Exception as exc:
            logger.warning("Could not delete chunks for document %s: %s", document_id, exc)

    def query(self, query_embedding: List[float], top_k: int = 4) -> List[RetrievedChunk]:
        collection = self._get_collection()
        total = collection.count()
        if total == 0:
            return []

        n_results = min(top_k, total)
        try:
            results = collection.query(
                query_embeddings=[query_embedding],
                n_results=n_results,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as exc:
            logger.exception("ChromaDB query failed")
            raise VectorStoreError("Vector search failed.") from exc

        documents = (results.get("documents") or [[]])[0]
        metadatas = (results.get("metadatas") or [[]])[0]
        distances = (results.get("distances") or [[]])[0]

        retrieved: List[RetrievedChunk] = []
        for doc_text, meta, distance in zip(documents, metadatas, distances):
            # Chroma cosine space returns distance = 1 - cosine_similarity in [0, 2].
            # Convert to bounded similarity score in [0, 1] where 1.0 is an exact match.
            similarity = max(0.0, min(1.0, 1.0 - float(distance)))
            retrieved.append(
                RetrievedChunk(
                    document_id=int(meta.get("document_id", 0)),
                    filename=str(meta.get("filename", "Unknown")),
                    chunk_index=int(meta.get("chunk_index", 0)),
                    text=str(doc_text),
                    distance=round(float(distance), 4),
                    similarity_score=round(similarity, 4),
                )
            )
        retrieved.sort(key=lambda item: item.similarity_score, reverse=True)
        return retrieved

    def count(self) -> int:
        try:
            return self._get_collection().count()
        except Exception:
            return 0


vector_store = ChromaVectorStore()
