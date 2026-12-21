"""Turn an uploaded file into structured (page/sheet, text) sections."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, datetime, time
from itertools import zip_longest

from charset_normalizer import from_bytes
from docx import Document as DocxDocument
from openpyxl import load_workbook
from openpyxl.worksheet.formula import ArrayFormula
from pypdf import PdfReader

from rag.errors import RagError

MAX_EXCEL_SHEETS = 100
MAX_EXCEL_ITERATED_ROWS = 200_000
MAX_TABLE_ROWS = 50_000
MAX_TABLE_COLS = 500
_MAX_HEADER_LEN = 80

_NUMERIC_RE = re.compile(r"^[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?%?$")
_DATE_RE = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:[T ]\d{1,2}:\d{2}(?::\d{2})?)?$|^\d{1,2}[-/]\d{1,2}[-/]\d{2,4}$")


@dataclass(frozen=True)
class Section:
    text: str
    page: int | None = None
    sheet: str | None = None
    kind: str = "text"


def _decode_text(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        match = from_bytes(data).best()
        if match is not None:
            return str(match)
        return data.decode("utf-8", errors="replace")


def _load_text(data: bytes) -> list[Section]:
    return [Section(_decode_text(data))]


def _load_pdf(data: bytes) -> list[Section]:
    reader = PdfReader(io.BytesIO(data))
    return [Section(page.extract_text() or "", page=number) for number, page in enumerate(reader.pages, 1)]


def _load_docx(data: bytes) -> list[Section]:
    document = DocxDocument(io.BytesIO(data))
    parts: list[str] = []
    for block in document.iter_inner_content():  # paragraphs and tables, in reading order
        if hasattr(block, "rows"):
            parts.extend(" | ".join(cell.text for cell in row.cells) for row in block.rows)
        else:
            parts.append(block.text)
    return [Section("\n\n".join(parts))]


def _format_formula(formula: object) -> str | None:
    if formula is None:
        return None
    if isinstance(formula, str):
        return formula if formula.startswith("=") else None
    if isinstance(formula, ArrayFormula) or hasattr(formula, "text"):
        text = str(getattr(formula, "text", "") or "").strip()
        if text:
            return text if text.startswith("=") else f"={text}"
    if type(formula).__name__.endswith("Formula"):
        return str(formula)
    return None


def _format_cell(value: object, formula: object = None) -> str:
    if value is None:
        formula_text = _format_formula(formula)
        if formula_text is not None:
            return f"[formula: {formula_text}; cached value unavailable]"
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return " ".join(str(value).split())


def _is_data_like_header_cell(text: str) -> bool:
    if not text:
        return False
    if len(text) > _MAX_HEADER_LEN:
        return True
    lowered = text.lower()
    if lowered in {"true", "false"}:
        return True
    stripped = text.lstrip("$€£৳¥₹ ")
    if _NUMERIC_RE.match(stripped) or _DATE_RE.match(text):
        return True
    return False


def _looks_like_header(first_row: list[str], other_rows: list[list[str]]) -> bool:
    # Conservative heuristic: rejects numeric/date/boolean/duplicate/sparse headers.
    # Unavoidable limitation: an all-text headerless table with unique short values in row 1
    # cannot be distinguished from a text header row without external schema metadata.
    if not other_rows:
        return False
    filled = [cell for cell in first_row if cell]
    if not filled:
        return False
    if any(_is_data_like_header_cell(cell) for cell in filled):
        return False
    if len({cell.lower() for cell in filled}) != len(filled):
        return False
    max_data_filled = max((sum(1 for cell in row if cell) for row in other_rows[:20]), default=0)
    if max_data_filled >= 2 and len(filled) * 2 < max_data_filled:
        return False
    return True


def _trim_row(cells: list[str]) -> list[str]:
    end = len(cells)
    while end > 0 and not cells[end - 1]:
        end -= 1
    trimmed = cells[:end]
    if len(trimmed) > MAX_TABLE_COLS:
        raise RagError(f"Table exceeds maximum supported column count ({MAX_TABLE_COLS}).")
    return trimmed


def _serialize_table(rows: list[list[str]], *, sheet: str | None = None) -> list[Section]:
    if not rows:
        return []
    first_row, other_rows = rows[0], rows[1:]
    if _looks_like_header(first_row, other_rows):
        headers = [cell or f"Column {i + 1}" for i, cell in enumerate(first_row)]
        data_rows = other_rows
    else:
        headers = [f"Column {i + 1}" for i in range(len(first_row))]
        data_rows = rows

    lines: list[str] = []
    if sheet:
        lines.append(f"Sheet: {sheet}")
    for row_num, row in enumerate(data_rows, 1):
        pairs = [
            f"{headers[i] if i < len(headers) else f'Column {i + 1}'}: {val}"
            for i, val in enumerate(row)
            if val
        ]
        if pairs:
            lines.append(f"Row {row_num}: {' | '.join(pairs)}")
    if not lines or (sheet and len(lines) == 1):
        return []
    return [Section("\n".join(lines), sheet=sheet, kind="table")]


def _detect_csv_delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:20])[:4096]
    if not sample.strip():
        return ","
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        return ","


def _load_csv(data: bytes) -> list[Section]:
    text = _decode_text(data)
    delimiter = _detect_csv_delimiter(text)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    rows: list[list[str]] = []
    for raw_row in reader:
        trimmed = _trim_row([_format_cell(cell) for cell in raw_row])
        if any(trimmed):
            rows.append(trimmed)
            if len(rows) > MAX_TABLE_ROWS:
                raise RagError(f"CSV exceeds maximum supported row count ({MAX_TABLE_ROWS}).")
    return _serialize_table(rows)


def _load_xlsx(data: bytes) -> list[Section]:
    wb_values = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    wb_formulas = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
    try:
        if len(wb_values.sheetnames) > MAX_EXCEL_SHEETS:
            raise RagError(f"Workbook exceeds maximum supported worksheet count ({MAX_EXCEL_SHEETS}).")
        sections: list[Section] = []
        for sheet_name in wb_values.sheetnames:
            ws_val = wb_values[sheet_name]
            ws_frm = wb_formulas[sheet_name]
            rows: list[list[str]] = []
            for xml_row_idx, (val_row, frm_row) in enumerate(
                zip_longest(
                    ws_val.iter_rows(values_only=True),
                    ws_frm.iter_rows(values_only=True),
                    fillvalue=(),
                ),
                1,
            ):
                if xml_row_idx > MAX_EXCEL_ITERATED_ROWS:
                    raise RagError(
                        f"Worksheet '{sheet_name}' exceeds maximum supported XML row count ({MAX_EXCEL_ITERATED_ROWS})."
                    )
                formatted = [
                    _format_cell(v, f)
                    for v, f in zip_longest(val_row or (), frm_row or (), fillvalue=None)
                ]
                trimmed = _trim_row(formatted)
                if any(trimmed):
                    rows.append(trimmed)
                    if len(rows) > MAX_TABLE_ROWS:
                        raise RagError(
                            f"Worksheet '{sheet_name}' exceeds maximum supported row count ({MAX_TABLE_ROWS})."
                        )
            sections.extend(_serialize_table(rows, sheet=sheet_name))
        return sections
    finally:
        wb_values.close()
        wb_formulas.close()


LOADERS = {
    ".md": _load_text,
    ".txt": _load_text,
    ".pdf": _load_pdf,
    ".docx": _load_docx,
    ".csv": _load_csv,
    ".xlsx": _load_xlsx,
}


def load(filename: str, data: bytes) -> list[Section]:
    suffix = "." + filename.rsplit(".", 1)[-1].lower()
    loader = LOADERS.get(suffix)
    if loader is None:
        raise RagError(f"Unsupported file type. Use one of: {', '.join(LOADERS)}.")
    try:
        sections = loader(data)
    except RagError:
        raise
    except Exception as error:
        raise RagError(f"Could not read the file ({type(error).__name__}).") from error
    sections = [s for s in sections if s.text.strip()]
    if not sections:
        raise RagError("No text found. Scanned PDFs are not supported yet.")
    return sections
