"""Extract clean syllabus text from uploaded PDF, DOCX, or TXT reference documents."""

import io

from docx import Document
from pypdf import PdfReader


MAX_SYLLABUS_CHARS = 18000


def extract_syllabus_document_text(filename: str, raw_bytes: bytes) -> str:
    """Extract plain text from a syllabus PDF, DOCX, or TXT file."""
    lower = (filename or "").lower()
    text = ""

    if lower.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(raw_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n".join(pages)
    elif lower.endswith(".docx"):
        doc = Document(io.BytesIO(raw_bytes))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        text = "\n".join(paragraphs)
    elif lower.endswith((".txt", ".md")):
        text = raw_bytes.decode("utf-8", errors="replace")
    else:
        raise ValueError("Unsupported syllabus file format. Upload a PDF, DOCX, or TXT file.")

    cleaned = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if not cleaned:
        raise ValueError("Uploaded syllabus document contained no readable text.")
    return cleaned[:MAX_SYLLABUS_CHARS]
