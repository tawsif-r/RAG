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


def test_csv_preserves_headers_bangla_unicode_and_missing_cells():
    csv_data = (
        "পণ্য,Price,Note\n"
        "চা পাতা,250,তাজা\n"
        "কফি,,Roasted\n"
    ).encode("utf-8-sig")
    [section] = loaders.load("catalog.csv", csv_data)
    assert section.kind == "table"
    assert section.page is None
    assert section.sheet is None
    assert "Row 1: পণ্য: চা পাতা | Price: 250 | Note: তাজা" in section.text
    assert "Row 2: পণ্য: কফি | Note: Roasted" in section.text


def test_csv_semicolon_and_headerless_fallback_keeps_all_rows():
    csv_data = b"101;Widget;25.50\n102;Gadget;30\n"
    [section] = loaders.load("items.csv", csv_data)
    assert "Row 1: Column 1: 101 | Column 2: Widget | Column 3: 25.50" in section.text
    assert "Row 2: Column 1: 102 | Column 2: Gadget | Column 3: 30" in section.text


def test_xlsx_multi_sheet_uncached_formula_and_no_page_misuse():
    from openpyxl import Workbook

    wb = Workbook()
    ws1 = wb.active
    ws1.title = "Products"
    ws1.append(["Item", "Qty"])
    ws1.append(["পেন", 10])
    ws1.append(["Total", "=SUM(B2:B2)"])

    wb.create_sheet("EmptySheet")

    ws3 = wb.create_sheet("Policies")
    ws3.append(["Topic", "Rule"])
    ws3.append(["Return", "7 days"])

    buf = io.BytesIO()
    wb.save(buf)

    sections = loaders.load("data.xlsx", buf.getvalue())
    assert len(sections) == 2
    assert [s.sheet for s in sections] == ["Products", "Policies"]
    assert all(s.page is None for s in sections)
    assert "Sheet: Products" in sections[0].text
    assert "Row 1: Item: পেন | Qty: 10" in sections[0].text
    assert "[formula: =SUM(B2:B2); cached value unavailable]" in sections[0].text
    assert "Sheet: Policies" in sections[1].text
    assert "Row 1: Topic: Return | Rule: 7 days" in sections[1].text


def test_xlsx_chunking_keeps_rows_intact_and_repeats_sheet_header():
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Inventory"
    ws.append(["SKU", "Description"])
    for i in range(1, 7):
        ws.append([f"SKU-{i}", f"Item description number {i}"])

    buf = io.BytesIO()
    wb.save(buf)

    sections = loaders.load("inv.xlsx", buf.getvalue())
    chunks = chunk(sections, size=110, overlap=20)
    assert len(chunks) > 1
    assert all(c.sheet == "Inventory" for c in chunks)
    assert all(c.page is None for c in chunks)
    assert all(c.text.startswith("Sheet: Inventory\n") for c in chunks)
    joined = "\n".join(c.text for c in chunks)
    for i in range(1, 7):
        assert f"SKU: SKU-{i} | Description: Item description number {i}" in joined


def test_xlsx_safeguard_rejects_excessive_worksheets(monkeypatch):
    from openpyxl import Workbook

    monkeypatch.setattr(loaders, "MAX_EXCEL_SHEETS", 2)
    wb = Workbook()
    wb.create_sheet("S2")
    wb.create_sheet("S3")
    buf = io.BytesIO()
    wb.save(buf)

    with pytest.raises(RagError, match="worksheet count"):
        loaders.load("many.xlsx", buf.getvalue())


@pytest.mark.parametrize("name,data", [("empty.csv", b"  \n  "), ("bad.xlsx", b"not-a-zip"), ("book.xlsm", b"x")])
def test_invalid_csv_and_xlsx_rejected(name, data):
    with pytest.raises(RagError):
        loaders.load(name, data)


def test_xlsx_array_formula_and_formula_object_preserved_when_uncached():
    from openpyxl import Workbook
    from openpyxl.worksheet.formula import ArrayFormula

    wb = Workbook()
    ws = wb.active
    ws.title = "Calc"
    ws.append(["Label", "Result"])
    ws.append(["Sum", ArrayFormula("B2:B2", "=SUM(A1:A1)")])
    buf = io.BytesIO()
    wb.save(buf)

    [section] = loaders.load("calc.xlsx", buf.getvalue())
    assert "[formula: =SUM(A1:A1); cached value unavailable]" in section.text

    class CustomFormula:
        def __str__(self) -> str:
            return "CUSTOM(1,2)"

    assert loaders._format_cell(None, CustomFormula()) == "[formula: CUSTOM(1,2); cached value unavailable]"


def test_oversized_single_row_chunking_preserves_content_and_sheet_context():
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "LongNotes"
    ws.append(["ID", "Details"])
    long_text = " ".join(f"token{i}" for i in range(40))
    ws.append(["ROW-99", long_text])
    buf = io.BytesIO()
    wb.save(buf)

    sections = loaders.load("long.xlsx", buf.getvalue())
    chunks = chunk(sections, size=90, overlap=15)
    assert len(chunks) > 1
    assert all(c.sheet == "LongNotes" for c in chunks)
    assert all(c.page is None for c in chunks)
    assert all(c.text.startswith("Sheet: LongNotes\n") for c in chunks)
    combined = " ".join(c.text for c in chunks)
    assert "ROW-99" in combined
    for i in range(40):
        assert f"token{i}" in combined


def test_xlsx_empty_xml_rows_safeguard_triggers_rag_error(monkeypatch):
    from openpyxl import Workbook

    monkeypatch.setattr(loaders, "MAX_EXCEL_ITERATED_ROWS", 5)
    wb = Workbook()
    ws = wb.active
    for row_idx in range(1, 9):
        ws.cell(row=row_idx, column=1, value=None)
    buf = io.BytesIO()
    wb.save(buf)

    with pytest.raises(RagError, match="XML row count"):
        loaders.load("sparse.xlsx", buf.getvalue())


def test_all_text_headerless_csv_preserves_all_row_values():
    csv_data = b"Bangladesh,Dhaka\nIndia,New Delhi\n"
    [section] = loaders.load("countries.csv", csv_data)
    assert "Bangladesh" in section.text
    assert "Dhaka" in section.text
    assert "India" in section.text
    assert "New Delhi" in section.text
