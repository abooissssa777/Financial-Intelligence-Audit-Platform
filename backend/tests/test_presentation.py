"""Livestock, opposite balances, transactions without cash and finance costs. Every company and figure here is fictional."""

from decimal import Decimal as D

import pytest
from openpyxl import Workbook

from app.engine import statements as st
from app.engine.lines import is_animal, suggest

from .test_audit_file import agree, checks, download, needs_office
from .test_flow import code, map_file, upload, year
from .test_statements import CHOICES, books, confirm_lines, post, report, row, values  # noqa: F401
from .workbooks import save

ZERO, END = D(0), "2025-12-31"
CA, NCA = "asset_current", "asset_non_current"


@pytest.mark.parametrize(
    ("section", "name", "group", "line"),
    [
        (CA, "المدينون", "", "receivables_gross"), (CA, "مدينون متنوعون", "", "prepayments"), (CA, "أرصدة مدينة أخرى", "", "prepayments"),
        (CA, "ضريبة القيمة المضافة المدينة", "", "prepayments"), (CA, "فرع المدينة المنورة", "", None), (CA, "صندوق فرع المدينة المنورة", "", "cash"),
        (CA, "بطاقات مدى", "", "cash"), (CA, "مدى - نقاط البيع", "", "cash"), (CA, "خطابات ضمان بنكية", "", "prepayments"), (CA, "Bank guarantees", "", "prepayments"),
        (CA, "عجول تسمين", "المخزون", "biological_current"), (CA, "أغنام", "", "biological_current"), (CA, "مخزون حاشي", "", "biological_current"),
        (NCA, "أبقار حلوب", "", "biological_non_current"), (CA, "Livestock - sheep", "Inventory", "biological_current"),
        (CA, "أعلاف عجول", "مخزون", "inventory_cost"), (CA, "لحم حاشي مبرد", "مخزون", "inventory_cost"), (CA, "عجلات سيارات", "مخزون", "inventory_cost"),
        (CA, "مضادات حيوية", "مخزون", "inventory_cost"), (NCA, "مباني حظائر المواشي", "أصول ثابتة", "ppe_cost"), (CA, "عملاء مواشي", "", "receivables_gross"),
    ],
)  # fmt: skip
def test_debtors_guarantees_and_animals(section, name, group, line):
    assert suggest("asset", section, False, name, group) == line


def test_gains_of_animals_and_associates():
    assert suggest("income", "income_other", False, "أرباح تقييم الأغنام بالقيمة العادلة") == "biological_gain"
    assert suggest("expense", "expense_other", False, "خسائر القيمة العادلة للأصول الحيوية") == "biological_gain"
    assert suggest("income", "income_other", False, "حصة في أرباح شركات زميلة") == "associates_share"
    assert is_animal("Camels") and not is_animal("Camel feed") and not is_animal(None)


def period(end: dict, start: dict, *entries) -> tuple[st.Period, dict]:
    full = lambda x: {k: D(v) for k, v in x.items()}
    assert sum(end.values()) == sum(start.values()) == 0
    return st.Period(st.Snapshot(full(end)), st.Snapshot(full(start)), entries=list(entries)), {k: k for k in {*end, *start}}


def test_a_gain_in_fair_value_is_profit_and_not_cash():
    # Animals of 100 grew in value by 30, and 20 more were bought
    p, m = period({"cash": 30, "biological_current": 150, "biological_gain": -30, "capital": -150}, {"cash": 50, "biological_current": 100, "capital": -150})
    profit, cash = values(st.profit_or_loss(p, m)), values(st.cash_flows(p, m))
    assert profit["biological_gain"] == profit["operating_profit"] == 30 and profit["gross_profit"] == 0
    assert (cash["cf_biological_gain"], cash["cf_wc_biological"], cash["net_operating"], cash["cash_end"]) == (-30, -20, -20, 30)


def test_a_share_of_results_is_not_cash():
    # The share is 40 and 15 of it was paid out as a dividend
    p, m = period({"cash": 25, "investments": 125, "associates_share": -40, "capital": -110}, {"cash": 10, "investments": 100, "capital": -110})
    profit, cash = values(st.profit_or_loss(p, m)), values(st.cash_flows(p, m))
    assert (profit["associates_share"], profit["operating_profit"], profit["profit_before_zakat"]) == (40, 0, 40)
    assert (cash["net_operating"], cash["cf_investments"], cash["cash_end"]) == (0, 15, 25)


def test_finance_costs_paid_have_their_own_row():
    owed = [st.Entry("e", "interest_payables", D(8), "accruals"), st.Entry("s", "interest_payables", D(-2), "accruals")]
    end, start = {"cash": 86, "accruals": -8, "finance_cost_paid": 20, "capital": -98}, {"cash": 100, "accruals": -2, "capital": -98}
    p, m = period(end, start)
    plain = values(st.cash_flows(p, m))
    assert (plain["cf_finance_cost"], plain["cf_interest_paid"], plain["cf_wc_accruals"]) == (20, -20, 6)
    p, m = period(end, start, *owed)
    cash = values(st.cash_flows(p, m))
    assert cash["cf_interest_paid"] == -14 and "cf_wc_accruals" not in cash and cash["cash_end"] == plain["cash_end"] == 86


def test_a_merger_is_left_out_of_the_cash_flows():
    # An investment of 500 becomes equipment of 380 and inventories of 120, and equipment of 10 is bought for cash
    p, m = period(
        {"cash": 90, "ppe_cost": 390, "inventory_cost": 120, "capital": -600}, {"cash": 100, "investments": 500, "capital": -600},
        *st.between("a", "investments", "ppe_cost", D(380)), *st.between("b", "investments", "inventory_cost", D(120)),
    )  # fmt: skip
    cash = values(st.cash_flows(p, m))
    assert cash["cf_capex_net"] == cash["cash_change"] == -10 and not {"cf_investments", "cf_wc_inventory"} & {*cash}
    assert (cash["nc_move_ppe_cost"], cash["nc_move_inventory_cost"], cash["nc_move_investments"]) == (380, 120, -500)
    # Bought with shares
    p, m = period({"ppe_cost": 70, "capital": -70}, {"capital": 0}, *st.between("c", "capital", "ppe_cost", D(70)))
    cash = values(st.cash_flows(p, m))
    assert cash["cash_change"] == 0 and cash["nc_move_capital"] == cash["nc_move_ppe_cost"] == 70


# ---- through the application


ACCOUNTS = {  # code: name, opening, debit, credit, line
    "1101": ("الصندوق", 5000, 2000, 2560, "cash"), "1103": ("بنك مكشوف", 0, 0, 300, "cash"), "1301": ("أغنام", 2000, 900, 0, "inventory_cost"),
    "1501": ("معدات", 0, 3800, 0, "ppe_cost"), "1601": ("استثمار في شركة", 4000, 0, 3800, "investments"),
    "2101": ("رواتب مستحقة", -1000, 0, 200, "accruals"), "2102": ("إيجار مستحق", 0, 450, 0, "accruals"), "3101": ("رأس المال", -10000, 0, 0, "capital"),
    "4101": ("المبيعات", 0, 0, 1700, "revenue_gross"), "4201": ("أرباح القيمة العادلة للأغنام", 0, 0, 100, "biological_gain"),
    "4301": ("حصة في نتائج شركات زميلة", 0, 0, 150, "associates_share"), "5201": ("رواتب", 0, 1500, 0, "admin_expenses"), "5301": ("فوائد", 0, 160, 0, "finance_cost_paid"),
}  # fmt: skip


@pytest.fixture
def farm(world):
    w = world
    december = year(w)[-1]
    wb = Workbook()
    ws = wb.active
    ws.append(["رقم الحساب", "اسم الحساب", "رصيد افتتاحي", "حركة مدين", "حركة دائن", "رصيد ختامي"])
    for number, (name, opening, debit, credit, _) in ACCOUNTS.items():
        ws.append([number, name, opening, debit, credit, opening + debit - credit])
    batch = upload(w.acc, w.path, save(wb))
    post(w, map_file(w.acc, w.path, batch, period_id=december["id"], movement_scope="ytd", create_missing_accounts=True))
    confirm_lines(w, **{f"a{k}": v[-1] for k, v in ACCOUNTS.items()})
    return w


def add(w, expect=201, **body):
    return w.acc("POST", f"{w.path}/statement-entries", expect, json={"as_of": END, "reason": "made-up"} | body)


def points(r, name):
    return [i["params"] for i in r["issues"] if i["code"] == name]


def test_opposite_balances_are_told_and_shown_apart(farm):
    w = farm
    r = report(w.exe, w)
    found = {p["from_line"]: p for p in points(r, "st_opposite")}
    assert {k: (p["amount"], p["count"], p["to_line"]) for k, p in found.items()} == {"accruals": ("450.00", 1, "prepayments"), "cash": ("300.00", 1, None)}
    assert row(r, "position", "accruals")[0] == "750.00"
    move = {"kind": "reclass", "gross": True, "amount": "450", "from_line": "accruals", "to_line": "prepayments"}
    assert code(add(w, 422, **move | {"to_line": "tax_receivable"})) == "entry_lines"
    assert code(add(w, 422, **move | {"kind": "dividends"})) == "entry_lines"
    assert code(add(w, 422, **move | {"amount": "-450"})) == "entry_amount"
    assert add(w, **move)["amount"] == "-450.00"
    after = report(w.exe, w)
    assert row(after, "position", "accruals")[0] == "1200.00" and row(after, "position", "prepayments")[0] == "450.00"
    total = lambda x: D(row(x, "position", "total_assets")[0])
    assert total(after) == total(r) + 450 == D(row(after, "position", "total_equity_liabilities")[0])
    assert row(after, "profit", "net_profit") == row(r, "profit", "net_profit") and row(after, "cash_flows", "cash_end") == row(r, "cash_flows", "cash_end")
    assert [p["from_line"] for p in points(after, "st_opposite")] == ["cash"]


def test_livestock_in_inventories_is_pointed_out(farm):
    w = farm
    [p] = points(report(w.exe, w), "st_animals")
    assert (p["count"], p["amount"]) == (1, "2900.00")
    w.acc("PUT", f"{w.path}/statement-lines", json={"lines": {p["ids"][0]: "biological_current"}})
    r = report(w.exe, w)
    assert not points(r, "st_animals") and row(r, "position", "biological_current")[0] == "2900.00"
    assert row(r, "cash_flows", "cf_wc_biological")[0] == "-800.00"


def test_transactions_without_cash(farm):
    w = farm
    [p] = points(report(w.exe, w), "st_ask_non_cash")
    assert p["amount"] == "3950.00"  # 3,800, and the share of 150 that is no longer in the investment
    merger = {"kind": "non_cash", "amount": "3800", "from_line": "investments", "to_line": "ppe_cost"}
    for wrong in ({"to_line": "cash"}, {"to_line": "retained_earnings"}, {"to_line": "investments"}, {"to_line": "revenue_gross"}, {"to_line": None}):
        assert code(add(w, 422, **merger | wrong)) == "non_cash_lines"
    assert code(add(w, 422, **merger | {"amount": "-1"})) == "entry_amount"
    assert code(add(w, 422, **merger | {"as_of": "2031-01-01"})) == "entry_date"
    add(w, **merger)
    r = report(w.exe, w)
    assert not points(r, "st_ask_non_cash") and row(r, "cash_flows", "cf_investments")[0] == "150.00"
    assert not any(x["key"].startswith("cf_capex") for x in r["statements"]["cash_flows"]["rows"])
    assert row(r, "cash_flows", "nc_move_ppe_cost")[0] == "3800.00" and row(r, "cash_flows", "cash_end")[0] == "4140.00"


@needs_office
@pytest.mark.parametrize("lang", ["ar", "en"])
def test_the_file_follows(farm, lang, tmp_path):
    w = farm
    add(w, kind="reclass", gross=True, amount="450", from_line="accruals", to_line="prepayments")
    add(w, kind="non_cash", amount="3800", from_line="investments", to_line="ppe_cost")
    owed = [{"kind": "interest_payables", "as_of": d, "amount": a, "line": "accruals"} for d, a in (("2024-12-31", "10"), (END, "35"))]
    w.acc("PUT", f"{w.path}/statement-answers", json={"answers": owed, "reason": "made-up"})
    assert row(report(w.exe, w), "cash_flows", "cf_interest_paid")[0] == "-135.00"
    content = download(w, lang)
    assert agree(content, tmp_path) > 150
    from io import BytesIO

    from openpyxl import load_workbook

    assert set(checks(load_workbook(BytesIO(content), data_only=True)).values()) == {"مطابق" if lang == "ar" else "Agrees"}


def test_zakat_and_analysis_with_an_account_that_has_no_line(farm):
    w = farm
    w.acc("POST", f"{w.path}/accounts", 201, json={"code": "9999", "name_ar": "حساب غير مستخدم", "type": "asset"})
    # A trial balance lists accounts that hold nothing, and they need no line
    wb = Workbook()
    ws = wb.active
    ws.append(["رقم الحساب", "اسم الحساب", "رصيد افتتاحي", "حركة مدين", "حركة دائن", "رصيد ختامي"])
    for number, (name, opening, debit, credit, _) in ACCOUNTS.items():
        ws.append([number, name, opening, debit, credit, opening + debit - credit])
    ws.append(["9999", "حساب غير مستخدم", 0, 0, 0, 0])
    december = next(p for y in w.acc("GET", f"{w.path}/fiscal-years") for p in y["periods"] if p["end_date"] == END)
    b = map_file(w.acc, w.path, upload(w.acc, w.path, save(wb)), period_id=december["id"], movement_scope="ytd")
    w.acc("POST", f"{w.path}/imports/{b['id']}/submit")
    w.mgr("POST", f"{w.path}/imports/{b['id']}/approve", json={"replace": True, "reason": "newer"})
    assert w.exe("GET", f"{w.path}/zakat", params={"end": END})["items"]
    assert not report(w.exe, w)["blocked"]
    a = w.exe("GET", f"{w.path}/analysis", params={"start": "2025-01-01", "end": END})
    assert not a["blocked"]
    download(w)


def test_who_prepared_the_statements_cannot_approve_them(farm):
    w = farm
    body = {"start": "2025-01-01", "end": END, "accept_points": True}
    url = f"{w.path}/statements/approval"
    e = w.mgr("POST", f"{w.path}/statement-entries", 201, json={"kind": "dividends", "as_of": END, "amount": "5", "reason": "made-up"})
    assert code(w.mgr("POST", url, 403, json=body)) == "separate_approver_required"
    w.admin("PATCH", f"/admin/companies/{w.a}", json={"require_separate_approver": False})
    a = w.mgr("POST", url, 201, json=body)
    w.mgr("POST", f"{url}/{a['id']}/undo", json={"reason": "made-up"})
    w.admin("PATCH", f"/admin/companies/{w.a}", json={"require_separate_approver": True})
    w.mgr("POST", f"{w.path}/statement-entries/{e['id']}/cancel", json={"reason": "made-up"})
    w.mgr("POST", url, 201, json=body)  # only the import is left, and another person prepared it
