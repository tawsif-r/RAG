import io

import pytest
from docx import Document

from rag import loaders
from rag.chunking import chunk
from rag.errors import RagError
from rag.ingest import clean_filename


def test_text_is_loaded_and_chunked_with_overlap():
    words = " ".join(f"word{i}" for i in range(200))
    chunks = chunk(loaders.load("a.txt", words.encode()), size=100, overlap=20)
    assert len(chunks) > 1
    assert all(len(c.text) <= 100 for c in chunks)
    assert chunks[0].text.split()[-1] in chunks[1].text


def test_docx_keeps_paragraphs_and_tables():
    document = Document()
    document.add_paragraph("Quarterly report")
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Revenue"
    table.rows[0].cells[1].text = "42"
    buffer = io.BytesIO()
    document.save(buffer)
    [section] = loaders.load("r.docx", buffer.getvalue())
    assert "Quarterly report" in section.text and "Revenue | 42" in section.text


def _pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode()
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R"
        b"/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer\n<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % xref


def test_pdf_keeps_page_numbers():
    [section] = loaders.load("a.pdf", _pdf("Hello from page one"))
    assert section.page == 1 and "Hello from page one" in section.text


@pytest.mark.parametrize("name,data", [("a.pdf", b"not a pdf"), ("a.txt", b"   "), ("a.exe", b"x")])
def test_unreadable_files_are_rejected(name, data):
    with pytest.raises(RagError):
        loaders.load(name, data)


@pytest.mark.parametrize("name", ["", ".env", "..", "a.exe", "x/.hidden.md"])
def test_bad_file_names(name):
    with pytest.raises(RagError):
        clean_filename(name)


def test_paths_are_stripped_from_file_names():
    assert clean_filename("../../etc/notes.md") == "notes.md"
    assert clean_filename("C:\\docs\\notes.md") == "notes.md"
