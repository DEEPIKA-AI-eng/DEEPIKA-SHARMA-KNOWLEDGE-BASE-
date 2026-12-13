"""Turn an uploaded file into searchable chunks."""
import io
import json
from pathlib import Path

import config
import models
import store


def read_pages(data, suffix):
    if suffix == ".pdf":
        from pypdf import PdfReader
        return [(i, page.extract_text() or "")
                for i, page in enumerate(PdfReader(io.BytesIO(data)).pages, 1)]
    if suffix == ".docx":
        from docx import Document
        return [(1, "\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs))]
    if suffix in (".txt", ".md"):
        return [(1, data.decode("utf-8-sig"))]
    raise ValueError("Allowed types: PDF, DOCX, TXT, MD")


def chunk(text, size=900, overlap=150):
    """Split into overlapping pieces so a fact on a boundary is not lost."""
    text = " ".join(text.split())
    for start in range(0, len(text), size - overlap):
        yield text[start:start + size]
        if start + size >= len(text):
            break


def ingest(filename, data):
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise ValueError("File is larger than 10 MB")
    pages = read_pages(data, Path(filename).suffix.lower())
    parts = [(page, part) for page, text in pages for part in chunk(text)]
    if not parts:
        raise ValueError("No text found (scanned PDFs are not supported)")
    # Embed everything first, so a failure leaves no half-saved document.
    rows = [(page, part, json.dumps(models.embed(part))) for page, part in parts]
    with store.db() as conn:
        doc_id = conn.execute("INSERT INTO documents(title) VALUES (?)", (filename,)).lastrowid
        conn.executemany(
            "INSERT INTO chunks(document_id, page, text, embedding) VALUES (?, ?, ?, ?)",
            [(doc_id, *row) for row in rows])
    store.audit("document_added", document_id=doc_id, chunks=len(rows))
    return len(rows)
