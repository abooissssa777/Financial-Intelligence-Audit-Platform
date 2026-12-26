"""Turn an uploaded workbook or CSV into plain text cells, exactly as stored."""

import csv
import io
import re
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from openpyxl import load_workbook

MAX_UNPACKED = 300 * 1024 * 1024
MAX_COLUMNS = 100


class UnreadableFile(Exception):
    def __init__(self, code: str, **params):
        super().__init__(code)
        self.code, self.params = code, params


@dataclass
class Sheet:
    name: str
    rows: list[list[str]]


def cell_text(value: object, number_format: str = "General") -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).upper()
    if isinstance(value, int):
        # "001101" stored as a number with a 000000 format keeps its leading zeros
        width = len(number_format) if re.fullmatch("0+", number_format) else 0
        return str(value).zfill(width)
    if isinstance(value, float):
        if value.is_integer() and abs(value) < 1e15:
            return cell_text(int(value), number_format)
        return format(Decimal(f"{value:.15g}"), "f")  # Excel itself keeps 15 significant digits
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time().isoformat() == "00:00:00" else value.isoformat(" ")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _trim(rows: list[list[str]]) -> list[list[str]]:
    while rows and not any(c.strip() for c in rows[-1]):
        rows.pop()
    width = max((i + 1 for r in rows for i, c in enumerate(r) if c.strip()), default=0)
    return [(r + [""] * width)[:width] for r in rows]


def _excel(content: bytes, max_rows: int) -> list[Sheet]:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
                raise UnreadableFile("file_too_large")
        values = load_workbook(io.BytesIO(content), data_only=True)
        formulas = load_workbook(io.BytesIO(content), data_only=False)
    except UnreadableFile:
        raise
    except Exception as e:
        raise UnreadableFile("file_unreadable") from e
    sheets = []
    for ws in values.worksheets:
        if ws.max_row > max_rows + 50:
            raise UnreadableFile("too_many_rows", max=max_rows)
        source = formulas[ws.title]
        rows = []
        for r, cells in enumerate(ws.iter_rows(max_col=min(ws.max_column, MAX_COLUMNS))):
            out = []
            for c, cell in enumerate(cells):
                out.append(cell_text(cell.value, cell.number_format))
                if cell.value is None and source.cell(r + 1, c + 1).data_type == "f":
                    # Saved without a calculated value: show the formula, which then fails as a number
                    out[-1] = str(source.cell(r + 1, c + 1).value)
            rows.append(out)
        rows = _trim(rows)
        if rows:
            sheets.append(Sheet(ws.title, rows))
    return sheets


def _csv(content: bytes, max_rows: int) -> list[Sheet]:
    if b"\x00" in content[:4096] and not content.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise UnreadableFile("file_unreadable")
    encodings = ["utf-16"] if content.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "cp1256"]
    for encoding in encodings:
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise UnreadableFile("file_unreadable")
    sample = text[:20000]
    delimiter = max(",;\t|", key=lambda d: sum(line.count(d) > 0 for line in sample.splitlines()))
    # "," appears inside amounts in ;-separated files, so prefer a stronger separator when present everywhere
    lines = [ln for ln in sample.splitlines()[:-1] or sample.splitlines() if ln.strip()]
    for d in ";\t|":
        if lines and all(d in ln for ln in lines):
            delimiter = d
    try:
        rows = _trim([r[:MAX_COLUMNS] for r in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)])
    except csv.Error as e:
        raise UnreadableFile("file_unreadable") from e
    if len(rows) > max_rows + 50:
        raise UnreadableFile("too_many_rows", max=max_rows)
    return [Sheet("CSV", rows)] if rows else []


def read_file(filename: str, content: bytes, max_rows: int = 50_000) -> list[Sheet]:
    suffix = filename.lower().rsplit(".", 1)[-1]
    if suffix in {"xlsx", "xlsm"}:
        sheets = _excel(content, max_rows)
    elif suffix == "csv":
        sheets = _csv(content, max_rows)
    elif suffix == "xls":
        raise UnreadableFile("old_excel_format")
    else:
        raise UnreadableFile("file_type_unsupported")
    if not sheets:
        raise UnreadableFile("file_empty")
    return sheets
