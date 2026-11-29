from __future__ import annotations

import hashlib
import io
from datetime import datetime, timezone
from pathlib import Path

from openai import OpenAI

from app.config import get_settings
from app.rag import store

CHUNK_SIZE = 800
CHUNK_OVERLAP = 100
ALLOWED_EXT = {".pdf", ".txt", ".md", ".docx"}


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Fixed-size character chunks with overlap. Whitespace is normalised first."""
    if size <= overlap:
        raise ValueError("size must be greater than overlap")
    text = " ".join(text.split())
    if not text:
        return []
    chunks: list[str] = []
    step = size - overlap
    for start in range(0, len(text), step):
        piece = text[start : start + size].strip()
        if piece:
            chunks.append(piece)
        if start + size >= len(text):
            break
    return chunks


def embed(texts: list[str]) -> list[list[float]]:
    s = get_settings()
    if not s.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")
    client = OpenAI(api_key=s.openai_api_key)
    vectors: list[list[float]] = []
    for i in range(0, len(texts), 64):
        batch = texts[i : i + 64]
        resp = client.embeddings.create(model=s.embedding_model, input=batch)
        vectors.extend(d.embedding for d in resp.data)
    return vectors


def extract_text(filename: str, data: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext in (".txt", ".md"):
        return data.decode("utf-8", errors="ignore")
    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n".join((p.extract_text() or "") for p in reader.pages)
    if ext == ".docx":
        from docx import Document

        doc = Document(io.BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs)
    raise ValueError(f"Unsupported file type: {ext}")


def ingest_document(
    *, source: str, source_type: str, text: str, url: str = ""
) -> int:
    """Chunk + embed + replace any existing chunks for `source`. Returns chunk count."""
    chunks = chunk_text(text)
    if not chunks:
        store.replace_source(source, [])
        return 0
    vectors = embed(chunks)
    now = datetime.now(timezone.utc).isoformat()
    rows = [
        {
            "id": hashlib.sha1(f"{source}:{i}".encode()).hexdigest(),
            "text": c,
            "vector": v,
            "source": source,
            "source_type": source_type,
            "url": url,
            "created_at": now,
        }
        for i, (c, v) in enumerate(zip(chunks, vectors))
    ]
    return store.replace_source(source, rows)
