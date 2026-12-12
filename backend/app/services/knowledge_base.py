import hashlib
import logging
import re
from pathlib import Path
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import KnowledgeDocument
from app.rag.chunker import chunk_text
from app.rag.embeddings import EmbeddingError, embed_texts
from app.rag.vector_store import VectorStoreError, vector_store
from app.utils.text_extraction import (
    SUPPORTED_EXTENSIONS,
    DocumentExtractionError,
    extract_text_from_file,
)

logger = logging.getLogger(__name__)


class KnowledgeBaseValidationError(Exception):
    """Raised when uploaded document validation fails."""


def _sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    return re.sub(r"[^A-Za-z0-9._-]", "_", base) or "document"


def ingest_document(
    db: Session,
    filename: str,
    content: bytes,
) -> Tuple[KnowledgeDocument, bool]:
    """
    Validate, extract, chunk, embed, and store a knowledge-base document.

    Returns (KnowledgeDocument, is_duplicate).
    """
    safe_name = Path(filename or "").name.strip()
    if not safe_name:
        raise KnowledgeBaseValidationError("Filename is required.")

    ext = Path(safe_name).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise KnowledgeBaseValidationError(
            f"Unsupported file type '{ext or 'unknown'}'. Please upload a PDF, TXT, or DOCX file."
        )

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(content) == 0:
        raise KnowledgeBaseValidationError("The uploaded file is empty (0 bytes).")
    if len(content) > max_bytes:
        raise KnowledgeBaseValidationError(
            f"File exceeds the maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB."
        )

    file_hash = hashlib.sha256(content).hexdigest()
    existing: Optional[KnowledgeDocument] = (
        db.query(KnowledgeDocument)
        .filter(
            KnowledgeDocument.file_hash == file_hash,
            KnowledgeDocument.status == "Processed",
        )
        .first()
    )
    if existing:
        logger.info("Duplicate upload detected for '%s' (existing id=%s)", safe_name, existing.id)
        return existing, True

    doc = KnowledgeDocument(
        filename=safe_name,
        file_hash=file_hash,
        file_type=ext.lstrip(".").upper(),
        file_size=len(content),
        status="Processing",
        chunk_count=0,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    upload_dir = settings.resolved_upload_dir
    upload_dir.mkdir(parents=True, exist_ok=True)
    disk_path = upload_dir / f"{doc.id}_{_sanitize_filename(safe_name)}"
    disk_path.write_bytes(content)

    try:
        extracted_text = extract_text_from_file(disk_path, safe_name)
        chunks = chunk_text(
            extracted_text,
            chunk_size=settings.CHUNK_SIZE,
            chunk_overlap=settings.CHUNK_OVERLAP,
        )
        if not chunks:
            raise DocumentExtractionError(
                f"No text chunks could be created from '{safe_name}'."
            )

        embeddings = embed_texts(chunks)
        vector_store.add_document_chunks(
            document_id=doc.id,
            filename=safe_name,
            file_type=doc.file_type,
            chunks=chunks,
            embeddings=embeddings,
        )

        doc.status = "Processed"
        doc.chunk_count = len(chunks)
        doc.error_message = None
        db.commit()
        db.refresh(doc)
        return doc, False

    except (DocumentExtractionError, EmbeddingError, VectorStoreError) as exc:
        logger.warning("Document processing failed for '%s': %s", safe_name, exc)
        vector_store.delete_document_chunks(doc.id)
        doc.status = "Failed"
        doc.chunk_count = 0
        doc.error_message = str(exc)
        db.commit()
        db.refresh(doc)
        return doc, False
    except Exception as exc:
        logger.exception("Unexpected error processing document '%s'", safe_name)
        vector_store.delete_document_chunks(doc.id)
        doc.status = "Failed"
        doc.chunk_count = 0
        doc.error_message = "An unexpected error occurred while processing this document."
        db.commit()
        db.refresh(doc)
        return doc, False


def list_documents(db: Session) -> List[KnowledgeDocument]:
    return (
        db.query(KnowledgeDocument)
        .order_by(KnowledgeDocument.created_at.desc(), KnowledgeDocument.id.desc())
        .all()
    )


def delete_document(db: Session, document_id: int) -> bool:
    doc = db.query(KnowledgeDocument).filter(KnowledgeDocument.id == document_id).first()
    if not doc:
        return False
    vector_store.delete_document_chunks(document_id)
    for path in settings.resolved_upload_dir.glob(f"{document_id}_*"):
        try:
            path.unlink()
        except OSError:
            pass
    db.delete(doc)
    db.commit()
    return True
