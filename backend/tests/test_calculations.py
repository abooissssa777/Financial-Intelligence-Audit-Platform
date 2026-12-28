"""Zakat, doubtful debts and the dashboard's order through the application. Every company and figure here is fictional."""

import io
from decimal import Decimal as D

import pytest
from openpyxl import Workbook, load_workbook

from .test_audit_file import agree, needs_office
from .test_excel_views import view_faults
from .test_flow import code, map_file, upload
from .test_statements import CHOICES, books, confirm_lines, post  # noqa: F401
from .workbooks import save

END = "2025-12-31"
HEAD = [None, "Invoice Date", "At Date", "1-30", "31-60", "61-90", "91-120", "Older", "Total"]


@pytest.fixture
def ready_books(books):  # noqa: F811
    confirm_lines(books, **CHOICES)
    return books


def zakat(w, expect=200, **body):
    return w.acc("PUT", f"{w.path}/zakat", expect, json={"end": END} | body)


def confirm_all(w, **other):
    """Every row with the treatment proposed for it, or the one given."""
    found = w.acc("GET", f"{w.path}/zakat", params={"end": END})
    items = {i["key"]: {"treatment": i["proposed"], "amount": i["amount"]} | other.get(i["key"], {}) for i in found["items"]}
    return zakat(w, items=items)


def test_zakat_waits_for_every_decision(ready_books):
    w = ready_books
    assert w.exe("GET", f"{w.path}/zakat/dates") == [{"start": "2025-01-01", "end": END, "year": "2025", "whole": True}]
    r = w.exe("GET", f"{w.path}/zakat", params={"end": END})
    assert not r["final"] and r["result"] is None and r["steps"] == [] and r["days"] == 365
    assert r["open"] == {"items": len(r["items"]), "adjustments": True, "partners": True}
    assert code(w.exe("GET", f"{w.path}/zakat/file", 409, params={"end": END})) == "calculation_open"
    assert code(w.exe("PUT", f"{w.path}/zakat", 403, json={"end": END, "no_adjustments": True})) == "forbidden"
    ppe = next(i for i in r["items"] if i["key"] == "ppe")
    assert ppe["amount"] == "2200000.00" and [a["code"] for a in ppe["accounts"]] == ["1501", "1502"]  # cost less depreciation
    r = confirm_all(w)
    assert r["open"] == {"items": 0, "adjustments": True, "partners": True}
    assert zakat(w, no_adjustments=True, adjustments=[])["open"] == {"items": 0, "adjustments": False, "partners": True}
    r = zakat(w, partners="saudi")
    x = r["result"]
    # Equity 3,000,000 + 1,234,000 + profit 577,234.55 + allowance 124,900
    assert r["final"] and x["equity"] == "4936134.55" and x["deducted"] == "2200000.00"
    # Loan 900,000 and end of service 462,541 are below the assets deducted, and all non-current assets are
    assert (x["long"], x["excluded"], x["liabilities"]) == ("1362541.00", "0.00", "1362541.00")
    assert x["base"] == x["final"] == "4098675.55" and x["limit"] is None
    assert D(x["zakat"]) == (D("4098675.55") * D("0.025") * 365 / 354).quantize(D("0.01")) and r["steps"][-1]["value"] == x["zakat"]
    assert "calculation.zakat" in [e["action"] for e in w.mgr("GET", f"{w.path}/audit-log")]


def test_zakat_treatments_adjustments_and_partners(ready_books):
    w = ready_books
    confirm_all(w)
    amounts = {i["key"]: i["amount"] for i in w.acc("GET", f"{w.path}/zakat", params={"end": END})["items"]}
    bad = lambda expect, key, **x: code(zakat(w, expect, items={key: x}))
    assert bad(422, "cash", treatment="equity", amount=amounts["cash"]) == "zakat_treatment"
    assert bad(409, "cash", treatment="keep", amount="1") == "zakat_amount_changed"
    assert bad(422, "inventory", treatment="deduct", part="999999999", amount=amounts["inventory"]) == "zakat_part"
    assert bad(422, "inventory", treatment="keep", part="5", amount=amounts["inventory"]) == "zakat_part"
    r = zakat(w, items={"inventory": {"treatment": "deduct", "part": "50000", "amount": amounts["inventory"], "note": "spare parts"}})
    assert next(i for i in r["items"] if i["key"] == "inventory")["part"] == "50000.00"
    r = zakat(w, adjustments=[
        {"label": "إيجار بلا مستندات", "account": "5202", "effect": "add", "amount": "30000"}, {"label": "أخرى", "effect": "less", "amount": "5000.50"},
    ])  # fmt: skip
    assert r["adjustments_total"] == "24999.50"
    people = [{"name": "شريك أ", "share": "60", "saudi": True}, {"name": "Partner B", "share": "40", "saudi": False}]
    assert code(zakat(w, 422, partners=people[:1])) == "zakat_shares"
    r = zakat(w, partners=people)
    x = r["result"]
    assert r["saudi_share"] == "60" and x["deducted_current"] == "50000.00" and D(x["current_added"]) > 0
    assert D(x["saudi_base"]) == (D(x["final"]) * D("0.6")).quantize(D("0.01"))

    # Another trial balance for the same date brings back the question for the balances it changed, and only those
    accounts = {a["code"]: a["id"] for a in w.acc("GET", f"{w.path}/statement-lines")["accounts"]}
    w.acc("PUT", f"{w.path}/statement-lines", json={"lines": {accounts["1101"]: "other_current_assets"}})
    r = w.exe("GET", f"{w.path}/zakat", params={"end": END})
    assert not r["final"] and {i["key"] for i in r["items"] if not i["confirmed"]} == {"cash", "other_current_assets"}
    assert next(i for i in r["items"] if i["key"] == "cash")["changed"]


@needs_office
@pytest.mark.parametrize("lang", ["ar", "en"])
def test_the_zakat_report_recalculates(ready_books, tmp_path, lang):
    w = ready_books
    r = confirm_all(w)
    inventory = next(i for i in r["items"] if i["key"] == "inventory")
    zakat(w, items={"inventory": {"treatment": "deduct", "part": "50000", "amount": inventory["amount"]}, "ppe": {"treatment": "deduct", "part": "1000000", "amount": "2200000.00"}})
    zakat(w, adjustments=[{"label": "x" * 40, "effect": "add", "amount": "30000"}])
    r = zakat(w, partners=[{"name": "أ", "share": "75", "saudi": True}, {"name": "ب", "share": "25", "saudi": False}])
    assert D(r["result"]["excluded"]) > 0
    content = w.exe("GET", f"{w.path}/zakat/file", params={"end": END, "lang": lang}).content
    assert agree(content, tmp_path) > 40 and not view_faults(content)
    ws = load_workbook(io.BytesIO(content), data_only=True).worksheets[0]
    due = next(row[1].value for row in ws.iter_rows() if row[0].value in ("الزكاة المستحقة", "Zakat due"))
    assert f"{due:.2f}" == r["result"]["zakat"]


# ---- doubtful debts

CONTROL = D("2468429.40")  # customers in the trial balance


def ageing_file(rows, head=HEAD) -> bytes:
    """An aged receivable report as Odoo exports it: no title above the names, a total at the end, and a filters sheet."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Aged Receivable"
    ws.append([None, "As of 12/31/2025"])
    ws.append([])
    ws.append(head)
    for name, *amounts in rows:
        ws.append([name, None, *amounts, sum(amounts)])
    ws.append(["Total", None, *(sum(x) for x in zip(*(r[1:] for r in rows), strict=True)), sum(sum(r[1:]) for r in rows)])
    wb.create_sheet("Filters").append(["Company", "Palm"])
    return save(wb)


def post_ageing(w, period, rows):
    b = map_file(w.acc, w.path, upload(w.acc, w.path, ageing_file(rows), "customer_ageing"), period_id=period["id"])
    assert b["summary"]["errors"] == 0, b["summary"]
    return post(w, b)


ROWS = [
    ("مؤسسة الأولى", 1_000_000, 400_000, 200_000, 0, 0, 0), ("شركة الثانية", 500_000, 100_000, 0, 50_000, -30_000, 40_000),
    ("مؤسسة المتعثر", 0, 0, 0, 0, 0, 250_000), ("عميل دفع زيادة", -41_570.6, 0, 0, 0, 0, 0),
]  # fmt: skip


def matrix(w, expect=200, **body):
    return w.acc("PUT", f"{w.path}/doubtful-debts", expect, json={"end": END, "method": "experience"} | body)


def test_ageing_import(ready_books):
    w = ready_books
    b = upload(w.acc, w.path, ageing_file(ROWS), "customer_ageing")
    p = w.acc("GET", f"{w.path}/imports/{b['id']}/preview")
    assert p["suggested"] == {"partner": 0, "not_due": 2, "band1": 3, "band2": 4, "band3": 5, "band4": 6, "band5": 7, "total": 8}
    gap = {k: v for k, v in p["suggested"].items() if k != "band2"}
    assert code(map_file(w.acc, w.path, b, 422, mapping=gap, period_id=w.december["id"])) == "ageing_bands"
    b = map_file(w.acc, w.path, b, period_id=w.december["id"])
    assert [(x["first"], x["last"]) for x in b["bands"]] == [(None, None), (1, 30), (31, 60), (61, 90), (91, 120), (121, None)]
    assert [i["code"] for i in b["summary"]["issues"]] == ["partner_match"]
    post(w, b)
    assert w.acc("GET", f"{w.path}/doubtful-debts/dates") == [{"end": END, "has_tb": True}]
    # The template goes through the same import
    content = w.acc("GET", f"{w.path}/imports/templates/customer_ageing").content
    wb = load_workbook(io.BytesIO(content))
    sheet = wb.worksheets[0]
    sheet["A2"], sheet["C2"], sheet["H2"] = "عميل", 10, 10  # the total as Excel would have worked it out
    b = upload(w.acc, w.path, save(wb), "customer_ageing")
    b = map_file(w.acc, w.path, b, period_id=w.december["id"])
    assert (b["summary"]["accounts"], b["summary"]["errors"], len(b["bands"])) == (1, 0, 6)


def test_doubtful_debts_from_experience(ready_books, tmp_path):
    w = ready_books
    post_ageing(w, w.december, ROWS)
    get = lambda: w.acc("GET", f"{w.path}/doubtful-debts", params={"end": END})
    r = get()
    assert r["method"] is None and all(b["rate"] is None for b in r["bands"]) and r["result"] is None  # nothing is proposed
    # The second customer's credit of 30,000 settles part of its 40,000
    assert [b["amount"] for b in r["bands"]] == ["1500000.00", "500000.00", "200000.00", "50000.00", "0.00", "260000.00"]
    assert (D(r["control"]), r["credits"], r["recorded"], r["issues"]) == (CONTROL, "41570.60", "124900.00", [])
    r = matrix(w, rates={"not_due": "1", "1-30": "3"})
    assert r["result"] is None and r["open"] == ["31-60", "61-90", "121-"]
    assert matrix(w, source="the last three years")["bands"][1]["rate"] == "3"  # rates that are not sent stay
    assert code(matrix(w, 422, rates={"1-45": "3"})) == "doubtful_invalid"
    named = {"name": "مؤسسة المتعثر", "rate": "60", "note": "in court"}
    assert code(matrix(w, 422, specific=[named | {"name": "عميل دفع زيادة"}])) == "doubtful_invalid"
    r = matrix(w, rates={"not_due": "1", "1-30": "3", "31-60": "10", "61-90": "25.5", "91-120": "50", "121-": "80"}, specific=[named], source="last five years")
    assert [b["allowance"] for b in r["bands"]] == ["15000.00", "15000.00", "20000.00", "12750.00", "0.00", "8000.00"]
    assert r["specific"][0]["allowance"] == "150000.00"
    assert r["result"] == {"needed": "220750.00", "recorded": "124900.00", "difference": "95850.00"} and r["final"]
    assert code(w.exe("GET", f"{w.path}/doubtful-debts", 403, params={"end": END})) == "forbidden"
    content = w.aud("GET", f"{w.path}/doubtful-debts/file", params={"end": END}).content
    assert not view_faults(content)
    if needs_office.args[0] is False:
        assert agree(content, tmp_path) > 40
    # The customer pays: the rate that was theirs is named, and the calculation waits
    post_batch = next(b for b in w.mgr("GET", f"{w.path}/imports") if b["kind"] == "customer_ageing")
    w.mgr("POST", f"{w.path}/imports/{post_batch['id']}/undo", 201, json={"reason": "wrong month"})
    assert code(w.acc("GET", f"{w.path}/doubtful-debts", 404, params={"end": END})) == "no_statement_data"
    post_ageing(w, w.december, [ROWS[0], ("شركة الثانية", 868_429.4, 0, 0, 0, 0, 0)])
    r = get()
    assert [i["code"] for i in r["issues"]] == ["dd_specific_gone"] and r["result"] is None


def test_a_total_that_differs_stops_the_calculation(ready_books):
    w = ready_books
    post_ageing(w, w.december, ROWS[:2])
    r = matrix(w, rates=dict.fromkeys(("not_due", "1-30", "31-60", "61-90", "91-120", "121-"), "1"))
    assert [i["code"] for i in r["issues"]] == ["dd_gap"] and r["result"] is None
    assert code(w.acc("GET", f"{w.path}/doubtful-debts/file", 409, params={"end": END})) == "calculation_open"


def test_doubtful_debts_from_past_ageings(ready_books, tmp_path):
    w = ready_books
    periods = w.mgr("GET", f"{w.path}/fiscal-years")[0]["periods"]
    post_ageing(w, w.december, ROWS)
    r = matrix(w, method="history", after_default="70", forward="10")
    assert [i["code"] for i in r["issues"]] == ["dd_no_history"] and r["result"] is None
    post_ageing(w, periods[10], [("مؤسسة الأولى", 800_000, 500_000, 0, 20_000, 0, 0), ("شركة الثانية", 200_000, 0, 100_000, 0, 60_000, 0)])
    post_ageing(w, periods[9], [("مؤسسة الأولى", 900_000, 0, 40_000, 0, 0, 0), ("شركة الثانية", 0, 200_000, 0, 80_000, 0, 0)])
    r = matrix(w, method="history", after_default="70", forward="10")
    # Not due: 500,000 of 900,000, then 400,000 of 800,000 and 100,000 of 200,000
    steps = r["history"]["steps"]
    assert (steps[0]["owed"], steps[0]["moved"]) == ("1900000.00", "1000000.00")
    assert (steps[1]["owed"], steps[1]["moved"]) == ("700000.00", "300000.00")
    assert [i["code"] for i in r["issues"]] == ["dd_short_history"] and r["final"], r["issues"]
    assert r["bands"][-1]["rate"] == "77"  # 70 x 1.10
    assert [D(b["rate"]) for b in r["bands"]] == sorted(D(b["rate"]) for b in r["bands"])
    assert r["bands"][0]["rate"] and D(r["result"]["needed"]) == sum(D(b["allowance"]) for b in r["bands"])
    if needs_office.args[0] is False:
        assert agree(w.acc("GET", f"{w.path}/doubtful-debts/file", params={"end": END, "lang": "en"}).content, tmp_path) > 60
    # What was typed for the other method is still there
    assert matrix(w, rates={"not_due": "2"})["after_default"] == "70"


@needs_office
@pytest.mark.parametrize("lang", ["ar", "en"])
def test_the_ageing_note_in_the_statements_file(ready_books, tmp_path, lang):
    w = ready_books
    name = {"ar": "أعمار ديون العملاء", "en": "Ageing of receivables"}[lang]
    get = lambda: w.exe("GET", f"{w.path}/statements/file", params={"start": "2025-01-01", "end": END, "lang": lang}).content
    assert name not in load_workbook(io.BytesIO(get())).sheetnames
    post_ageing(w, w.december, ROWS)
    wb = load_workbook(io.BytesIO(get()), data_only=True)
    asked = lambda wb: [r[0].value for r in wb[{"ar": "إيضاحات مطلوبة", "en": "Notes to complete"}[lang]].iter_rows()]
    assert name in wb.sheetnames and any(x in asked(wb) for x in ("أعمار ديون العملاء", "Ageing of trade receivables"))
    matrix(w, rates=dict.fromkeys(("not_due", "1-30", "31-60", "61-90", "91-120", "121-"), "2"), specific=[{"name": "مؤسسة المتعثر", "rate": "60", "note": "in court"}])
    content = get()
    wb = load_workbook(io.BytesIO(content), data_only=True)
    cells = {r[0].value: [c.value for c in r[1:]] for r in wb[name].iter_rows() if r[0].value}
    assert cells[{"ar": "صافي أرصدة العملاء", "en": "Net customer balances"}[lang]][0] == float(CONTROL)
    assert cells[{"ar": "رصيد العملاء في ميزان المراجعة", "en": "Customers in the trial balance"}[lang]][0] == float(CONTROL)
    assert not any(x in asked(wb)[5:] for x in ("أعمار ديون العملاء", "Ageing of trade receivables"))
    assert not view_faults(content) and agree(content, tmp_path) > 300


def test_dashboard_order_is_kept_for_each_user(ready_books):
    w = ready_books
    url = f"{w.path}/dashboard-layout"
    assert w.exe("GET", url) == {"cards": []}
    w.exe("PUT", url, json={"cards": ["trend", "profit"]})
    w.exe("PUT", url, json={"cards": ["profit", "trend"]})
    assert w.exe("GET", url) == {"cards": ["profit", "trend"]} and w.mgr("GET", url) == {"cards": []}
    w.exe("PUT", url, 422, json={"cards": ["<b>"]})
    w.exe("PUT", url, json={"cards": []})
    assert w.exe("GET", url) == {"cards": []}
