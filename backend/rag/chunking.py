from __future__ import annotations

from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag.loaders import Section


@dataclass(frozen=True)
class Chunk:
    text: str
    page: int | None
    sheet: str | None = None


def _chunk_table(section: Section, size: int, splitter: RecursiveCharacterTextSplitter) -> list[Chunk]:
    lines = section.text.splitlines()
    if not lines:
        return []
    header = f"Sheet: {section.sheet}" if section.sheet and lines[0] == f"Sheet: {section.sheet}" else None
    records = lines[1:] if header else lines
    if not records:
        return []

    chunks: list[Chunk] = []
    current: list[str] = [header] if header else []
    current_len = len(header) if header else 0

    for record in records:
        added_len = (1 + len(record)) if current else len(record)
        if current and (len(current) > (1 if header else 0)) and current_len + added_len > size:
            chunks.append(Chunk("\n".join(current), page=section.page, sheet=section.sheet))
            current = [header] if header else []
            current_len = len(header) if header else 0
            added_len = (1 + len(record)) if current else len(record)

        if current_len + added_len > size:
            prefix = f"{header}\n" if header else ""
            for part in splitter.split_text(record):
                chunks.append(Chunk(f"{prefix}{part}", page=section.page, sheet=section.sheet))
            current = [header] if header else []
            current_len = len(header) if header else 0
        else:
            current.append(record)
            current_len += added_len

    if len(current) > (1 if header else 0):
        chunks.append(Chunk("\n".join(current), page=section.page, sheet=section.sheet))
    return chunks


def chunk(sections: list[Section], size: int, overlap: int) -> list[Chunk]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap)
    result: list[Chunk] = []
    for section in sections:
        if section.kind == "table":
            result.extend(_chunk_table(section, size, splitter))
        else:
            result.extend(
                Chunk(text, page=section.page, sheet=section.sheet)
                for text in splitter.split_text(section.text)
            )
    return result
