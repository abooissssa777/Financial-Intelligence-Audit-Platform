"""Turn an uploaded workbook or CSV into plain text cells, exactly as stored."""

import csv
import io
import re
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from html.parser import HTMLParser

import xlrd
from defusedxml import ElementTree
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


def _old_excel(content: bytes, max_rows: int) -> list[Sheet]:
    """The binary .xls that many local systems still export."""
    try:
        book = xlrd.open_workbook(file_contents=content, formatting_info=True, logfile=io.StringIO())
    except Exception as e:
        raise UnreadableFile("file_unreadable") from e
    sheets = []
    for ws in book.sheets():
        if ws.nrows > max_rows + 50:
            raise UnreadableFile("too_many_rows", max=max_rows)
        rows = []
        for r in range(ws.nrows):
            out = []
            for cell in ws.row(r)[:MAX_COLUMNS]:
                if cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        out.append(cell_text(xlrd.xldate_as_datetime(cell.value, book.datemode)))
                    except (ValueError, OverflowError):
                        out.append(cell_text(cell.value))
                elif cell.ctype == xlrd.XL_CELL_NUMBER:
                    form = book.format_map.get(book.xf_list[cell.xf_index].format_key)
                    out.append(cell_text(cell.value, form.format_str if form else "General"))
                elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                    out.append(cell_text(bool(cell.value)))
                elif cell.ctype == xlrd.XL_CELL_ERROR:
                    out.append(xlrd.error_text_from_code.get(cell.value, "#ERROR"))
                else:
                    out.append(str(cell.value))
            rows.append(out)
        if rows := _trim(rows):
            sheets.append(Sheet(ws.name, rows))
    return sheets


class _Tables(HTMLParser):
    """Rows of every table in a web page. Reports saved "as Excel" are often this under an .xls name."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self.cell: list[str] | None = None
        self.span, self.hidden = 1, 0

    def _end_cell(self):
        if self.cell is not None:
            if not self.rows:
                self.rows.append([])
            self.rows[-1] += ["".join(self.cell).strip(), *[""] * (self.span - 1)]
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "head"):
            self.hidden += 1
        elif tag == "tr":
            self._end_cell()
            self.rows.append([])
        elif tag in ("td", "th"):
            self._end_cell()
            span = dict(attrs).get("colspan") or "1"
            self.cell, self.span = [], min(int(span), MAX_COLUMNS) if span.isdigit() and int(span) else 1
        elif tag == "br" and self.cell is not None:
            self.cell.append(" ")

    def handle_endtag(self, tag):
        if tag in ("style", "script", "head"):
            self.hidden = max(0, self.hidden - 1)
        elif tag in ("td", "th", "tr", "table"):
            self._end_cell()

    def handle_data(self, data):
        if self.cell is not None and not self.hidden:
            self.cell.append(data)


def _web_page(text: str, max_rows: int) -> list[Sheet]:
    page = _Tables()
    page.feed(text)
    page.close()
    page._end_cell()
    rows = _trim([r[:MAX_COLUMNS] for r in page.rows if r])
    if len(rows) > max_rows + 50:
        raise UnreadableFile("too_many_rows", max=max_rows)
    return [Sheet("1", rows)] if rows else []


def _xml_excel(content: bytes, max_rows: int) -> list[Sheet]:
    """The XML form of Excel 2003."""
    ns = "{urn:schemas-microsoft-com:office:spreadsheet}"
    try:
        root = ElementTree.fromstring(content)
    except Exception as e:
        raise UnreadableFile("file_unreadable") from e
    sheets = []
    for n, ws in enumerate(root.iter(f"{ns}Worksheet"), 1):
        rows: list[list[str]] = []
        for row in ws.iter(f"{ns}Row"):
            at = row.get(f"{ns}Index", "")
            target = int(at) - 1 if at.isdigit() else len(rows)
            if target > max_rows + 50:
                raise UnreadableFile("too_many_rows", max=max_rows)
            rows += [[] for _ in range(target - len(rows))]
            out: list[str] = []
            for cell in row.iter(f"{ns}Cell"):
                at = cell.get(f"{ns}Index", "")
                if at.isdigit():
                    out += [""] * (min(int(at), MAX_COLUMNS) - 1 - len(out))
                data = cell.find(f"{ns}Data")
                out.append("" if data is None else "".join(data.itertext()))
                merged = cell.get(f"{ns}MergeAcross", "")
                out += [""] * (min(int(merged), MAX_COLUMNS) if merged.isdigit() else 0)
            rows.append(out[:MAX_COLUMNS])
        if rows := _trim(rows):
            sheets.append(Sheet(ws.get(f"{ns}Name") or str(n), rows))
    return sheets


def _decode(content: bytes) -> str:
    encodings = ["utf-16"] if content.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "cp1256"]
    for encoding in encodings:
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnreadableFile("file_unreadable")


def _csv(content: bytes, max_rows: int) -> list[Sheet]:
    if b"\x00" in content[:4096] and not content.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise UnreadableFile("file_unreadable")
    text = _decode(content)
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
    """The content decides how a file is read: systems often give one format the name of another."""
    suffix = filename.lower().rsplit(".", 1)[-1]
    if suffix not in {"xlsx", "xlsm", "xls", "csv", "txt", "tsv", "html", "htm", "xml"}:
        raise UnreadableFile("file_type_unsupported")
    start = content[:4096].replace(b"\x00", b"").lstrip(b"\xef\xbb\xbf\xff\xfe \t\r\n").lower()
    if content.startswith(b"PK"):
        sheets = _excel(content, max_rows)
    elif content.startswith(b"\xd0\xcf\x11\xe0") or (suffix == "xls" and content[:1] == b"\x09"):
        sheets = _old_excel(content, max_rows)
    elif start.startswith(b"<") and b"urn:schemas-microsoft-com:office:spreadsheet" in start and b"<html" not in start:
        sheets = _xml_excel(content, max_rows)
    elif start.startswith(b"<"):
        sheets = _web_page(_decode(content), max_rows)
    elif suffix in {"xlsx", "xlsm"}:
        raise UnreadableFile("file_unreadable")
    else:
        sheets = _csv(content, max_rows)
    if not sheets:
        raise UnreadableFile("file_empty")
    return sheets
