from pathlib import Path
import pymupdf
from docx import Document as DocxDocument

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".docx"}


class DocumentExtractionError(Exception):
    """Raised when a document cannot be validated or extracted."""


def extract_text_from_file(file_path: Path, filename: str) -> str:
    """Extract plain text from PDF, TXT, or DOCX files."""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DocumentExtractionError(
            f"Unsupported file type '{ext or 'unknown'}'. Supported formats are PDF, TXT, and DOCX."
        )

    if not file_path.exists() or file_path.stat().st_size == 0:
        raise DocumentExtractionError("The uploaded file is empty.")

    try:
        if ext == ".pdf":
            text = _extract_pdf(file_path)
        elif ext == ".txt":
            text = _extract_txt(file_path)
        else:
            text = _extract_docx(file_path)
    except DocumentExtractionError:
        raise
    except Exception as exc:
        raise DocumentExtractionError(
            f"Could not read '{filename}'. The file may be corrupted or encrypted."
        ) from exc

    cleaned = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    if not cleaned:
        raise DocumentExtractionError(
            f"No readable text could be extracted from '{filename}'. Please upload a text-based document."
        )
    return cleaned


def _extract_pdf(file_path: Path) -> str:
    pages: list[str] = []
    with pymupdf.open(file_path) as doc:
        if doc.needs_pass:
            raise DocumentExtractionError(
                f"'{file_path.name}' is password-protected and cannot be processed."
            )
        for page in doc:
            page_text = page.get_text("text")
            if page_text:
                pages.append(page_text)
    return "\n\n".join(pages)


def _extract_txt(file_path: Path) -> str:
    raw = file_path.read_bytes()
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise DocumentExtractionError("Unable to decode text file encoding.")


def _extract_docx(file_path: Path) -> str:
    doc = DocxDocument(str(file_path))
    parts: list[str] = []
    for paragraph in doc.paragraphs:
        if paragraph.text.strip():
            parts.append(paragraph.text.strip())
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n\n".join(parts)
