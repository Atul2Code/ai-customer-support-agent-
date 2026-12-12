from typing import List


def chunk_text(text: str, chunk_size: int = 650, chunk_overlap: int = 80) -> List[str]:
    """
    Split text into overlapping chunks targeting ~500-800 characters.

    Prefers paragraph, sentence, or whitespace boundaries near the end of each
    window so semantic context is preserved cleanly across chunks.
    """
    normalized = " ".join(text.replace("\r\n", "\n").split("\n\n"))
    # Preserve paragraph breaks while normalizing excessive inline whitespace
    paragraphs = [" ".join(p.split()) for p in text.replace("\r\n", "\n").split("\n\n")]
    clean_text = "\n\n".join(p for p in paragraphs if p).strip()
    if not clean_text:
        return []

    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and < chunk_size")

    if len(clean_text) <= chunk_size:
        return [clean_text]

    chunks: List[str] = []
    start = 0
    text_len = len(clean_text)

    while start < text_len:
        end = min(start + chunk_size, text_len)
        if end < text_len:
            split_at = _find_split_boundary(clean_text, start, end)
            if split_at > start:
                end = split_at

        chunk = clean_text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        if end >= text_len:
            break

        next_start = max(end - chunk_overlap, start + 1)
        # Align overlap start to word boundary when possible
        if next_start < text_len and not clean_text[next_start].isspace():
            space_idx = clean_text.find(" ", next_start, end)
            if space_idx != -1 and space_idx + 1 < end:
                next_start = space_idx + 1
        start = next_start

    return chunks


def _find_split_boundary(text: str, start: int, end: int) -> int:
    min_boundary = start + max(int((end - start) * 0.55), 1)
    window = text[min_boundary:end]

    for sep in ("\n\n", ". ", "? ", "! ", "\n", "; ", ", ", " "):
        idx = window.rfind(sep)
        if idx != -1:
            return min_boundary + idx + len(sep)
    return end
