"""Turn an uploaded file into (page number, text) sections."""

from __future__ import annotations

import io
from dataclasses import dataclass

from docx import Document as DocxDocument
from pypdf import PdfReader

from rag.errors import RagError


@dataclass(frozen=True)
class Section:
    text: str
    page: int | None = None


def _load_text(data: bytes) -> list[Section]:
    return [Section(data.decode("utf-8-sig", errors="replace"))]


def _load_pdf(data: bytes) -> list[Section]:
    reader = PdfReader(io.BytesIO(data))
    return [Section(page.extract_text() or "", number) for number, page in enumerate(reader.pages, 1)]


def _load_docx(data: bytes) -> list[Section]:
    document = DocxDocument(io.BytesIO(data))
    parts: list[str] = []
    for block in document.iter_inner_content():  # paragraphs and tables, in reading order
        if hasattr(block, "rows"):
            parts.extend(" | ".join(cell.text for cell in row.cells) for row in block.rows)
        else:
            parts.append(block.text)
    return [Section("\n\n".join(parts))]


LOADERS = {".md": _load_text, ".txt": _load_text, ".pdf": _load_pdf, ".docx": _load_docx}


def load(filename: str, data: bytes) -> list[Section]:
    suffix = "." + filename.rsplit(".", 1)[-1].lower()
    loader = LOADERS.get(suffix)
    if loader is None:
        raise RagError(f"Unsupported file type. Use one of: {', '.join(LOADERS)}.")
    try:
        sections = loader(data)
    except Exception as error:
        raise RagError(f"Could not read the file ({type(error).__name__}).") from error
    sections = [s for s in sections if s.text.strip()]
    if not sections:
        raise RagError("No text found. Scanned PDFs are not supported yet.")
    return sections
