"""The statements' Excel file, recalculated by LibreOffice from its formulas alone. Every company and figure here is fictional."""

import io
import os
import re
import shutil
import subprocess
from decimal import Decimal as D
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from openpyxl import Workbook, load_workbook

from app.engine.lines import LINES, face_title

from .test_flow import map_file, post_chart, upload, year
from .test_statements import CHOICES, books, confirm_lines, ledger, post, report, simple_tb  # noqa: F401
from .workbooks import save

OFFICE = shutil.which("soffice")
needs_office = pytest.mark.skipif(not OFFICE and not os.environ.get("CI"), reason="LibreOffice is not installed")
_CACHED = re.compile(r"(</f>)<v>[^<]*</v>")


def recalculate(content: bytes, folder) -> Workbook:
    """The file as a spreadsheet program works it out, after its stored results are taken away."""
    source, out = folder / "in.xlsx", folder / "out"
    with ZipFile(io.BytesIO(content)) as old, ZipFile(source, "w", ZIP_DEFLATED) as new:
        for x in old.infolist():
            data = old.read(x)
            new.writestr(x, _CACHED.sub(r"\1", data.decode()).encode() if x.filename.startswith("xl/worksheets/sheet") else data)
    profile = f"-env:UserInstallation=file://{folder}/profile"
    subprocess.run([OFFICE, profile, "--headless", "--convert-to", "xlsx", "--outdir", str(out), str(source)], check=True, capture_output=True, timeout=120)
    return load_workbook(out / "in.xlsx", data_only=True)


def agree(content: bytes, folder) -> int:
    """Each formula gives the result stored with it, which is the figure the program calculated."""
    live, stored, fresh = load_workbook(io.BytesIO(content)), load_workbook(io.BytesIO(content), data_only=True), recalculate(content, folder)
    count, wrong = 0, []
    for ws in live:
        for c in (c for r in ws.iter_rows() for c in r if c.data_type == "f"):
            a, b = stored[ws.title][c.coordinate].value, fresh[ws.title][c.coordinate].value
            count += 1
            if a != b if isinstance(a, str) else not isinstance(b, int | float) or abs(a - b) > 0.005:
                wrong.append((ws.title, c.coordinate, ws.cell(c.row, 1).value, c.value, a, b))
    assert not wrong, (len(wrong), wrong[:12])
    return count


def download(w, lang="ar", start="2025-01-01", end="2025-12-31", **extra) -> bytes:
    return w.exe("GET", f"{w.path}/statements/file", params={"start": start, "end": end, "lang": lang} | extra).content


def checks(wb: Workbook) -> dict[str, str]:
    """The checks on the first page: what each one compares -> its result."""
    rows = [r[:4] for r in wb.worksheets[0].iter_rows(values_only=True)]
    at = next(n for n, r in enumerate(rows) if r[3] in ("النتيجة", "Result"))
    return {r[0]: r[3] for r in rows[at + 1 :] if r[0]}


def test_names_of_lines_are_unique():
    """The formulas find the accounts of a figure by these names."""
    for n in (0, 1):
        faces, lines = {}, {}
        for key, x in LINES.items():
            assert faces.setdefault(face_title(x.face)[n].casefold(), x.face) == x.face
            assert lines.setdefault((x.ar, x.en)[n].casefold(), key) == key
            assert not set("*?~\"<>=") & set(face_title(x.face)[n] + (x.ar, x.en)[n])  # read as patterns by SUMIFS


@pytest.fixture
def full(books):  # noqa: F811
    """Partner lists, answers of every kind and a move between lines, all made up."""
    w = books
    confirm_lines(w, **CHOICES)
    for kind, rows, total in (
        ("customer_balances", [("مؤسسة أ", 2600000), ("=1+1", -131570.60)], 2468429.40),
        ("supplier_balances", [("مورد أ", -2000000), ("هيئة الزكاة والضريبة", 184747.70)], -1815252.30),
    ):
        post(w, map_file(w.acc, w.path, upload(w.acc, w.path, ledger(rows, total), kind), period_id=w.december["id"]))
    place = {"kind": "supplier_balances", "names": ["هيئة الزكاة والضريبة"], "line": "tax_receivable"}
    w.acc("PUT", f"{w.path}/partner-balances/placement", json=place)
    before, end = "2024-12-31", "2025-12-31"
    answers = [{"kind": "asset_payables", "as_of": d, "amount": a, "line": "accruals"} for d, a in ((before, "7000"), (end, "50000"))]
    answers += [{"kind": "asset_receivables", "as_of": d, "amount": a, "line": "prepayments"} for d, a in ((before, "0"), (end, "900"))]
    answers += [{"kind": "loans_due", "as_of": d, "amount": a} for d, a in ((before, "300000"), (end, "250000"))]
    answers += [{"kind": k, "starts": "2025-01-01", "as_of": end, "amount": a} for k, a in (("loans_received", "200000"), ("asset_financed", "3000"))]
    w.acc("PUT", f"{w.path}/statement-answers", json={"answers": answers, "reason": "=1+1 made-up"})
    entry = {"kind": "dividends", "as_of": end, "amount": "4000", "reason": "made-up"}
    w.acc("POST", f"{w.path}/statement-entries", 201, json=entry)
    return w


@needs_office
@pytest.mark.parametrize("lang", ["ar", "en"])
def test_every_formula_gives_the_figure_of_the_program(full, lang, tmp_path):
    content = download(full, lang)
    assert agree(content, tmp_path) > 400
    wb = load_workbook(io.BytesIO(content), data_only=True)
    ok = "مطابق" if lang == "ar" else "Agrees"
    found = checks(wb)
    assert len(found) == 9 and set(found.values()) == {ok}, found
    # Each figure of the position and of profit or loss is a formula, and equals the program's
    live, r, n = load_workbook(io.BytesIO(content)), report(full.exe, full), ("ar", "en").index(lang)
    for key, title in (("position", ("المركز المالي", "Financial position")[n]), ("profit", ("الربح أو الخسارة", "Profit or loss")[n])):
        shown = {c[0].value: c for c in wb[title].iter_rows()}
        for x in r["statements"][key]["rows"]:
            if x["kind"] != "heading":
                c = shown[x[lang]][2]
                assert D(str(c.value)) == D(x["values"][0]) and live[title][c.coordinate].data_type == "f"
    # Text from imported files stays text
    texts = [c for ws in live for row in ws.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=1+1")]
    assert len(texts) >= 2 and all(c.data_type == "s" for c in texts)


@needs_office
def test_an_adjustment_reaches_every_statement(full, tmp_path):
    """The auditor moves amounts between accounts of every kind: the statements follow and still agree with each other."""
    before = download(full)
    wb = load_workbook(io.BytesIO(before))
    tb = wb["ميزان المراجعة"]
    top = next(r for r in range(1, 20) if tb.cell(r, 2).value == "رقم الحساب")
    heads = {tb.cell(top, c).value: c for c in range(1, tb.max_column + 1)}
    debit, credit = (next(c for h, c in heads.items() if h.startswith("تسوية المراجع") and h.endswith(x)) for x in ("مدين", "دائن"))
    accounts = {tb.cell(r, 2).value: r for r in range(top + 1, tb.max_row)}
    assert len(accounts) == 22
    total = 0
    for n, r in enumerate(accounts.values()):  # a different amount on every account, balanced on the last
        if r != max(accounts.values()):
            tb.cell(r, debit if n % 2 else credit, 1000 + 7 * n)
            total += (1000 + 7 * n) * (1 if n % 2 else -1)
    tb.cell(max(accounts.values()), credit if total > 0 else debit, abs(total))
    fresh = recalculate(save(wb), tmp_path)
    found = checks(fresh)
    assert set(found.values()) == {"مطابق"}, found
    old, new = (load_workbook(io.BytesIO(before), data_only=True) if x is None else x for x in (None, fresh))
    cash = lambda b: next(r[2] for r in b["المركز المالي"].iter_rows(values_only=True) if r[0] == face_title("cash")[0])
    moved = sum((tb.cell(accounts[a], debit).value or 0) - (tb.cell(accounts[a], credit).value or 0) for a in ("1101", "1102"))
    assert moved and cash(new) - cash(old) == pytest.approx(moved)


@needs_office
@pytest.mark.parametrize("compare", ["year_end", "last_year"])
def test_part_of_a_year(world, compare, tmp_path):
    w = world
    this_year = {p["end_date"]: p for p in year(w, "2026-01-01")}
    w.mgr("POST", f"{w.path}/fiscal-years", 201, json={"name": "2025", "start_date": "2025-01-01"})
    last_year = {p["end_date"]: p for p in next(y for y in w.mgr("GET", f"{w.path}/fiscal-years") if y["name"] == "2025")["periods"]}
    post_chart(w)
    for periods, day, sales, start in ((this_year, "2026-03-31", 1000, 900), (this_year, "2026-06-30", 2500, 900), (last_year, "2025-03-31", 400, 100), (last_year, "2025-06-30", 700, 100)):
        post(w, map_file(w.acc, w.path, upload(w.acc, w.path, simple_tb(sales, start, -start)), period_id=periods[day]["id"], movement_scope="ytd"))
    confirm_lines(w, a1101="cash", a3201="retained_earnings", a4101="revenue_gross")
    for n, start in enumerate(("2026-04-01", "2026-01-01")):
        (tmp_path / str(n)).mkdir()
        content = download(w, start=start, end="2026-06-30", compare=compare)
        assert agree(content, tmp_path / str(n)) > 60
        found = checks(load_workbook(io.BytesIO(content), data_only=True))
        assert set(found.values()) == {"مطابق"}, found
    # One month, without the trial balance of the month before: nothing is made up
    (tmp_path / "m").mkdir()
    assert agree(download(w, start="2026-06-01", end="2026-06-30", compare=compare), tmp_path / "m") > 20


@needs_office
def test_reserves_and_last_years_open_profit(world, tmp_path):
    """Other comprehensive income, a reserve, profit made into capital, and income of last year that was never closed."""
    w = world
    december = year(w)[-1]
    post_chart(w)
    wb = Workbook()
    ws = wb.active
    ws.append(["رقم الحساب", "اسم الحساب", "رصيد افتتاحي", "حركة مدين", "حركة دائن", "رصيد ختامي"])
    accounts = {
        "1101": ("الصندوق", 1000, 700, 100, "cash"), "3101": ("رأس المال", -400, 0, 50, "capital"), "3301": ("احتياطي نظامي", -10, 0, 30, "statutory_reserve"),
        "3302": ("احتياطي إعادة قياس", -5, 0, 7, "other_comprehensive_reserve"), "3201": ("أرباح مبقاة", -285, 80, 0, "retained_earnings"),
        "2301": ("منافع الموظفين", 0, 7, 0, "end_of_service"), "4101": ("المبيعات", -900, 0, 700, "revenue_gross"), "5201": ("مصروفات", 600, 100, 0, "admin_expenses"),
    }  # fmt: skip
    for number, (name, opening, debit, credit, _) in accounts.items():
        ws.append([number, name, opening, debit, credit, opening + debit - credit])
    batch = upload(w.acc, w.path, save(wb))
    post(w, map_file(w.acc, w.path, batch, period_id=december["id"], movement_scope="ytd", create_missing_accounts=True))
    confirm_lines(w, **{f"a{k}": v[-1] for k, v in accounts.items()})
    entry = {"kind": "capitalised", "as_of": "2025-12-31", "amount": "50", "reason": "made-up"}
    w.acc("POST", f"{w.path}/statement-entries", 201, json=entry)
    content = download(w)
    assert agree(content, tmp_path) > 100
    shown = load_workbook(io.BytesIO(content), data_only=True)
    assert "الدخل الشامل" in shown.sheetnames and set(checks(shown).values()) == {"مطابق"}
    assert any("ربح السنة السابقة" in str(r[0]) for r in shown["تسويات العرض"].iter_rows(values_only=True))
