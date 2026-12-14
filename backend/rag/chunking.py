from __future__ import annotations

from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag.loaders import Section


@dataclass(frozen=True)
class Chunk:
    text: str
    page: int | None


def chunk(sections: list[Section], size: int, overlap: int) -> list[Chunk]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap)
    return [
        Chunk(text, section.page)
        for section in sections
        for text in splitter.split_text(section.text)
    ]
