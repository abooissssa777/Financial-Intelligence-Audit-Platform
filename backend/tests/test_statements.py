"""Mapping, financial statements and partner balances. Every company, name and figure here is fictional."""

import io
from decimal import Decimal as D

import pytest
from openpyxl import Workbook, load_workbook

from app.engine import partners
from app.engine import statements as st
from app.engine.lines import LINES, allowed, suggest
from app.engine.trial_balance import SourceRow

from .test_flow import code, map_file, post_chart, ready, upload, year
from .workbooks import save

# account: (line, opening, debit, credit). Worked out by hand below.
SMALL = {
    "cash": ("cash", 100, 905, 825),
    "customers": ("receivables_gross", 300, 900, 850),
    "allowance": ("receivables_allowance", -20, 5, 15),
    "stock": ("inventory_cost", 200, 500, 550),
    "machines": ("ppe_cost", 1000, 200, 100),
    "wear": ("ppe_depreciation", -400, 70, 90),
    "right": ("rou_cost", 0, 120, 0),
    "right_wear": ("rou_depreciation", 0, 0, 30),
    "suppliers": ("trade_payables", -250, 480, 500),
    "lease": ("lease_non_current", 0, 35, 125),
    "zakat_due": ("zakat_payable", -10, 10, 12),
    "dividends_due": ("dividends_payable", 0, 40, 60),
    "capital": ("capital", -500, 0, 0),
    "retained": ("retained_earnings", -420, 60, 0),
    "sales": ("revenue_gross", 0, 0, 900),
    "cost": ("cost_of_sales_direct", 0, 550, 0),
    "charge": ("credit_losses", 0, 15, 5),
    "wages": ("admin_expenses", 0, 60, 0),
    "machine_charge": ("admin_depreciation", 0, 90, 0),
    "right_charge": ("admin_rou", 0, 30, 0),
    "gain": ("disposal_gain", 0, 0, 25),
    "interest": ("finance_cost_lease", 0, 5, 0),
    "zakat": ("zakat", 0, 12, 0),
}
ZERO = D(0)


def small(**extra) -> tuple[st.Period, dict]:
    end = {a: D(o + d - c) for a, (_, o, d, c) in SMALL.items()}
    start = {a: D(o) for a, (_, o, _, _) in SMALL.items()}
    moves = {a: (D(d), D(c)) for a, (_, _, d, c) in SMALL.items()}
    assert sum(end.values()) == sum(start.values()) == 0, (sum(end.values()), sum(start.values()))
    values = {"movements": moves, "entries": [st.Entry("d", "dividends", D(60))]} | extra
    return st.Period(st.Snapshot(end), st.Snapshot(start, closes_year=True), True, **values), {a: v[0] for a, v in SMALL.items()}


def values(rows) -> dict:
    return {r["key"]: r["value"] for r in rows}


def test_small_company_by_hand():
    p, m = small()
    profit = values(st.profit_or_loss(p, m))
    assert (profit["gross_profit"], profit["admin"], profit["credit_losses"]) == (350, -180, -10)
    assert (profit["operating_profit"], profit["profit_before_zakat"], profit["net_profit"]) == (185, 180, 168)
    position = values(st.position(p.end, m))
    assert (position["ppe"], position["rou"], position["receivables"]) == (680, 90, 320)
    assert position["total_assets"] == position["total_equity_liabilities"] == 1420
    assert position["total_equity"] == 500 + 360 + 168

    cash = values(st.cash_flows(p, m))
    # Sold: cost 100, depreciation 70, gain 25, so 55 came in. Bought: 200.
    assert (cash["cf_capex"], cash["cf_proceeds"]) == (-200, 55)
    # Lease: 120 of new right-of-use without cash, interest 5, liability 90 at the end, so 35 was paid
    assert cash["cf_leases"] == -35
    assert (cash["cf_zakat_paid"], cash["cf_dividends"]) == (-10, -40)
    assert (cash["cf_wc_receivables"], cash["cf_wc_inventory"], cash["cf_wc_trade_payables"]) == (-50, 50, 20)
    assert cash["cash_change"] == 80 and cash["cash_end"] == 180

    equity = {r["key"]: r["value"] for r in st.changes_in_equity(p, m)["rows"]}
    assert equity == {"opening": 920, "net_profit": 168, "dividends": -60, "closing": 1028}


def details_agree(p: st.Period, m: dict):
    """The items behind every row that has details add up to the row, on every statement."""
    for rows in (st.position(p.end, m), st.profit_or_loss(p, m), st.comprehensive_income(p, m), st.cash_flows(p, m), st.changes_in_equity(p, m)["rows"]):
        for r in rows:
            if r["kind"] in ("heading", "subtotal", "total") and not r["parts"]:  # a total of the rows above it
                continue
            behind = st.details(p, m, r["parts"])
            assert sum(v for v, _ in behind.values()) == r["value"], (r["key"], behind)


def test_details_add_up_to_every_figure():
    p, m = small()
    details_agree(p, m)
    bought = next(r for r in st.cash_flows(p, m) if r["key"] == "cf_capex")
    behind = st.details(p, m, bought["parts"])
    assert behind["account", "machines"] == (-200, ("end", "start", "credit"))  # the additions, not the net change
    # Without movements, with last year's profit still open, and with moves between lines
    p, m = small(movements=None, entries=[st.Entry("a", "asset_payables", D(40), "trade_payables")])
    p.start.accounts |= {"sales": D(-30), "wages": D(30), "zakat": D(5), "retained": D(-425)}
    p.end.reclasses = [st.reclass("r", "lease_non_current", "lease_current", D(30))]
    details_agree(p, m)
    # A later part of the year, where income and expenses are differences
    p, m = small()
    p.start.closes_year, p.start_is_year_start = False, False
    p.start.accounts |= {"sales": D(-30), "wages": D(20), "zakat": D(10)}
    details_agree(p, m)


def test_assets_bought_and_sold_on_credit():
    """Made-up answers: 80 of the 200 bought is still owed, 15 was owed before, and 25 of the 55 sold is not received."""
    before = values(st.cash_flows(*small()))
    answers = [
        st.Entry("d", "dividends", D(60)), st.Entry("e", "asset_payables", D(80), "trade_payables"),
        st.Entry("s", "asset_payables", D(-15), "trade_payables"), st.Entry("b", "asset_receivables", D(25), "receivables_gross"),
    ]  # fmt: skip
    p, m = small(entries=answers)
    cash = values(st.cash_flows(p, m))
    assert (cash["cf_capex"], cash["cf_wc_trade_payables"]) == (-135, before["cf_wc_trade_payables"] - 65)
    assert (cash["cf_proceeds"], cash["cf_wc_receivables"]) == (30, before["cf_wc_receivables"] + 25)
    assert cash["cash_end"] == before["cash_end"] == 180
    assert (cash["nc_asset_payables"], cash["nc_asset_receivables"], cash["nc_leases"]) == (65, 25, 120)
    details_agree(p, m)
    # Two suppliers' balances kept on different lines
    p.entries[2] = st.Entry("s", "asset_payables", D(-15), "accruals")
    cash = values(st.cash_flows(p, m))
    assert (cash["cf_capex"], cash["cf_wc_trade_payables"], cash["cf_wc_accruals"]) == (-135, -60, 15) and cash["cash_end"] == 180


def loans(**extra) -> tuple[st.Period, dict]:
    """Made-up: a loan of 500 becomes 720. 400 came in cash, 100 paid a machine's seller directly, 280 was repaid."""
    lines = {"cash": "cash", "machine": "ppe_cost", "loan": "loans_non_current"}
    p = st.Period(
        st.Snapshot({"cash": D(620), "machine": D(100), "loan": D(-720)}), st.Snapshot({"cash": D(500), "loan": D(-500)}),
        movements={"cash": (D(400), D(280)), "machine": (D(100), ZERO), "loan": (D(280), D(500))}, **extra,
    )  # fmt: skip
    return p, lines


def test_loans_received_and_repaid():
    cash = values(st.cash_flows(*loans()))
    assert cash["cf_loans"] == 220 and cash["cf_capex"] == -100
    answers = [st.Entry("r", "loans_received", D(400)), st.Entry("f", "asset_financed", D(100))]
    p, m = loans(entries=answers)
    cash = values(st.cash_flows(p, m))
    assert (cash["cf_loans_received"], cash["cf_loans_repaid"]) == (400, -280) and "cf_loans" not in cash
    assert "cf_capex" not in cash and cash["nc_asset_financed"] == 100 and cash["cash_end"] == 620
    details_agree(p, m)


def test_part_due_within_a_year():
    p, m = small()  # the lease liability is 90
    due = lambda amount: st.due_within_year(p.end, m, "x", "lease_due", D(amount))
    p.end.reclasses = [due(30)]
    after = values(st.position(p.end, m))
    assert (after["lease_non_current"], after["lease_current"]) == (60, 30)
    assert due(30).amount == 0  # already so
    p.end.reclasses.append(due(20))
    assert values(st.position(p.end, m))["lease_current"] == 20
    assert due(91) is None and values(st.cash_flows(p, m))["cf_leases"] == -35


def test_unexplained_equity_is_shown_and_cash_still_agrees():
    p, m = small(entries=[])
    assert st.unexplained_equity(p, m) == -60
    cash = values(st.cash_flows(p, m))
    assert cash["cf_unexplained"] == -60 and cash["cash_end"] == 180
    assert any(r["key"] == "unexplained" and r["kind"] == "warning" for r in st.changes_in_equity(p, m)["rows"])


def test_without_movements_assets_are_net_and_without_a_start_nothing_is_invented():
    p, m = small(movements=None)
    cash = values(st.cash_flows(p, m))
    assert cash["cf_capex_net"] == -145 and "cf_proceeds" not in cash and cash["cash_end"] == 180
    p.start = None
    assert st.cash_flows(p, m) is None and st.changes_in_equity(p, m) is None
    assert values(st.profit_or_loss(p, m))["net_profit"] == 168  # the year starts from zero
    p.start_is_year_start = False
    assert st.profit_or_loss(p, m) is None


def test_every_line_takes_part_in_the_cash_flow_once():
    """A balance moving against cash on any line changes the cash flow by exactly that much."""
    for name, line in LINES.items():
        if name == "cash":
            continue
        end = {"c": D(-7), "x": D(7)}
        p = st.Period(st.Snapshot(end), st.Snapshot({"c": ZERO}), movements={"c": (ZERO, D(7)), "x": (D(7), ZERO)})
        rows = values(st.cash_flows(p, {"c": "cash", "x": name}))
        assert rows["cash_change"] == -7, (name, rows)
        position = values(st.position(p.end, {"c": "cash", "x": name}))
        assert position["total_assets"] == position["total_equity_liabilities"], line


def test_reclassification_moves_presentation_only():
    p, m = small()
    p.end.reclasses = [st.reclass("r", "lease_non_current", "lease_current", D(30))]
    after = values(st.position(p.end, m))
    assert (after["lease_non_current"], after["lease_current"]) == (60, 30) and after["total_liabilities"] == 392
    # A split of partners known at one date only must not look like a cash movement
    p.end.reclasses = [st.Entry("customers", "customer_balances", D(-40), "receivables_gross", "customer_advances")]
    assert values(st.position(p.end, m))["customer_advances"] == 40
    assert values(st.cash_flows(p, m))["cf_wc_receivables"] == -50


@pytest.mark.parametrize(
    ("kind", "section", "contra", "name", "group", "line"),
    [
        ("asset", "asset_current", False, "بنك الاختبار", "البنوك", "cash"),
        ("asset", "asset_current", False, "موظف تجريبي", "سلف العاملين", "prepayments"),
        ("asset", "asset_non_current", True, "مجمع اهلاك حقوق استخدام الأصول", "", "rou_depreciation"),
        ("asset", "asset_non_current", True, "مجمع الاستهلاك", "", "ppe_depreciation"),
        ("asset", "asset_non_current", False, "مستودع جديد", "أصول ثابتة تحت التنفيذ", "cwip"),
        ("liability", "liability_current", False, "مخصص خسائر ائتمانية متوقعة", "مخصصات", "receivables_allowance"),
        ("liability", "liability_current", False, "حساب موردين الزكاة", "الموردين", "trade_payables"),
        ("liability", "liability_current", False, "مخصص الزكاة", "مخصصات", "zakat_payable"),
        ("liability", "liability_current", False, "مكافأة نهاية الخدمة", "مخصصات", "end_of_service"),
        ("equity", None, False, "شريك تجريبي", "جاري الشركاء", "partners_current"),
        ("expense", "expense_admin", False, "م. الزكاة", "", "zakat"),
        ("expense", "expense_admin", False, "مصروف اهلاك حقوق الاستخدام", "", "admin_rou"),
        ("expense", "expense_cost_of_sales", False, "مصروف اهلاك تشغيلي", "", "cost_of_sales_depreciation"),
        ("asset", "asset_current", False, "حساب آخر", "", None),
        ("expense", None, False, "مصاريف متنوعة", "", None),
    ],
)
def test_suggestions(kind, section, contra, name, group, line):
    assert suggest(kind, section, contra, name, group) == line
    assert line is None or allowed(line, kind)


def test_partner_engine():
    rows = [
        SourceRow(1, {"partner": "مؤسسة التجربة", "balance": "150.25"}),
        SourceRow(2, {"partner": "عميل دفع مقدمًا", "balance": "-50"}),
        SourceRow(3, {"partner": "مجموعة النخيل", "balance": "10"}),  # not a total, whatever it starts with
        SourceRow(4, {"partner": "Total", "balance": "110.25"}),
    ]
    lines, issues, batch, totals = partners.validate(rows, {"partner", "balance"}, True, D("0.01"), D("110.25"))
    assert [ln.name for ln in lines] == ["مؤسسة التجربة", "عميل دفع مقدمًا", "مجموعة النخيل"]
    assert [i["code"] for i in batch] == ["partner_match"] and issues[2][0]["code"] == "partner_opposite"
    assert totals["closing"] == {"debit": "160.25", "credit": "50.00", "difference": "110.25"}
    batch = partners.validate(rows, {"partner", "balance"}, True, D("0.01"), D(100))[2]
    assert batch[0]["code"] == "partner_mismatch" and batch[0]["params"]["difference"] == "10.25"
    assert partners.check_mapping({"partner", "balance_debit"}) == "mapping_pair_incomplete"
    assert partners.is_tax_authority("هيئة الزكاة والضريبة") and not partners.is_tax_authority("Private Trading")


# ---- through the application


def confirm_lines(w, **choose):
    """Confirm every suggestion, and choose by hand for the accounts without one."""
    accounts = w.acc("GET", f"{w.path}/statement-lines")["accounts"]
    lines = {a["id"]: choose.get(f"a{a['code']}", a["suggested"]) for a in accounts if a["used"]}
    assert None not in lines.values(), [a["code"] for a in accounts if a["used"] and lines[a["id"]] is None]
    w.acc("PUT", f"{w.path}/statement-lines", json={"lines": lines})


CHOICES = {
    "a1301": "inventory_cost", "a1501": "ppe_cost", "a1401": "prepayments", "a1201": "receivables_gross", "a2101": "trade_payables",
    "a2201": "loans_non_current", "a4101": "revenue_gross", "a4102": "revenue_deductions", "a5101": "cost_of_sales_direct",
    "a5201": "admin_expenses", "a5202": "admin_expenses", "a5203": "admin_depreciation", "a5204": "admin_expenses",
    "a5301": "finance_cost_paid", "a1101": "cash", "a1102": "cash", "a1202": "receivables_allowance", "a1502": "ppe_depreciation",
}  # fmt: skip


def post(w, batch):
    w.acc("POST", f"{w.path}/imports/{batch['id']}/submit")
    return w.mgr("POST", f"{w.path}/imports/{batch['id']}/approve", json={})


def report(api, w, start="2025-01-01", end="2025-12-31", expect=200, **extra):
    return api("GET", f"{w.path}/statements", expect, params={"start": start, "end": end} | extra)


def row(r, statement, key):
    return next(x["values"] for x in r["statements"][statement]["rows"] if x["key"] == key)


def ledger(rows, total) -> bytes:
    """A partner ledger as Odoo exports it: the partner column has no title, and a filters sheet follows."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Partner Ledger"
    ws.append([None, "01/01/2025 - 31/12/2025"])
    ws.append([])
    ws.append([None, "Journal", "Account", "Invoice Date", "Due Date", "Matching", "Debit", "Credit", "Amount Currency", "Balance"])
    for name, balance in [*rows, ("Total", total)]:
        ws.append([name, None, None, None, None, None, 1, 1, None, balance])
    wb.create_sheet("Filters").append(["Company", "Palm"])
    return save(wb)


@pytest.fixture
def books(world):
    w = world
    w.december = year(w)[-1]
    post_chart(w)
    post(w, ready(w, w.december))
    return w


def test_statements_wait_for_confirmed_lines(books):
    w = books
    r = report(w.exe, w)
    assert r["blocked"] and len(r["unmapped"]) == 22 and "statements" not in r
    assert code(w.exe("GET", f"{w.path}/statements/file", 409, params={"start": "2025-01-01", "end": "2025-12-31"})) == "statements_blocked"
    accounts = w.acc("GET", f"{w.path}/statement-lines")["accounts"]
    wear, bank = (next(a for a in accounts if a["code"] == c) for c in ("1502", "1102"))
    assert wear["line"] is None and wear["suggested"] == "ppe_depreciation"
    assert bank["suggested"] == "cash" and bank["section"] is None
    assert code(w.acc("PUT", f"{w.path}/statement-lines", 422, json={"lines": {bank["id"]: "admin_expenses"}})) == "line_not_allowed"
    assert code(w.aud("PUT", f"{w.path}/statement-lines", 403, json={"lines": {bank["id"]: "cash"}})) == "forbidden"
    confirm_lines(w, **CHOICES)
    assert not report(w.exe, w)["blocked"]
    assert any(e["action"] == "account.map" for e in w.aud("GET", f"{w.path}/audit-log"))


def test_before_the_first_trial_balance_every_account_is_shown(world):
    post_chart(world)
    r = world.acc("GET", f"{world.path}/statement-lines")
    assert r["trial_balance"] is False and len(r["accounts"]) == 22 and all(a["used"] for a in r["accounts"])


def test_accounts_without_balances_hold_nothing_up(books):
    w = books
    # An account nobody has used, without a type
    w.acc("POST", f"{w.path}/accounts", 201, json={"code": "9999", "name_ar": "حساب غير مستخدم"})
    found = w.acc("GET", f"{w.path}/statement-lines")
    [idle] = [a for a in found["accounts"] if a["code"] == "9999"]
    assert found["trial_balance"] and not idle["used"]
    confirm_lines(w, **CHOICES)
    assert w.mgr("GET", f"{w.path}/overview")["unclassified"] == 0 and not report(w.exe, w)["blocked"]
    # Its line also says its type
    w.acc("PUT", f"{w.path}/statement-lines", json={"lines": {idle["id"]: "inventory_allowance"}})
    [now] = [a for a in w.acc("GET", f"{w.path}/accounts") if a["code"] == "9999"]
    assert (now["type"], now["section"], now["is_contra"]) == ("asset", "asset_current", True)


def test_annual_statements_agree_with_the_ledger(books):
    w = books
    confirm_lines(w, **CHOICES)
    r = report(w.exe, w)
    assert row(r, "profit", "revenue") == ["7129299.75", None]
    assert row(r, "profit", "gross_profit")[0] == "2025079.40" and row(r, "profit", "net_profit")[0] == "577234.55"
    assets, claims = row(r, "position", "total_assets"), row(r, "position", "total_equity_liabilities")
    assert assets == claims and None not in assets  # the comparative comes from the opening balances
    assert row(r, "position", "receivables")[0] == "2343529.40"  # net of the allowance
    assert row(r, "cash_flows", "cash_start")[0] == "1329560.75" and row(r, "cash_flows", "cash_end")[0] == "1771266.25"
    found = {i["code"] for i in r["issues"]}
    asked = {"st_ask_asset_payables", "st_ask_loans_received", "st_ask_loans_due", "st_ask_comparative"}
    assert {"st_no_customer_balances", "st_no_supplier_balances", "st_no_comparative"} | asked == found and not r["final"]
    bank = next(a for a in r["accounts"] if a["code"] == "1102")
    source = w.exe("GET", f"{w.path}/imports/{bank['batch_id']}/rows/{bank['source_row_id']}")
    assert source["raw"][source["mapping"]["closing_debit"]] == "1729766"

    for lang, title in (("ar", "المركز المالي"), ("en", "Financial position")):
        params = {"start": "2025-01-01", "end": "2025-12-31", "lang": lang}
        sheet = load_workbook(io.BytesIO(w.exe("GET", f"{w.path}/statements/file", params=params).content))[title]
        cells = {c[0].value: c[1].value for c in sheet.iter_rows()}
        assert D(str(cells["إجمالي الأصول" if lang == "ar" else "Total assets"])) == D(assets[0])
    assert code(w.outsider("GET", f"{w.path}/statements", 404, params={"start": "2025-01-01", "end": "2025-12-31"})) == "not_found"
    assert code(report(w.exe, w, "2024-01-01", "2024-12-31", 404)) == "no_statement_data"


def test_partner_balances_are_split_and_traced(books):
    w = books
    confirm_lines(w, **CHOICES)
    # Customers in the trial balance: 2,468,429.40. Suppliers: -1,815,252.30.
    b = upload(w.acc, w.path, ledger([("مؤسسة أ", 2600000), ("مؤسسة ب", -131570.60)], 2468429.40), "customer_balances")
    b = map_file(w.acc, w.path, b, period_id=w.december["id"])
    assert b["mapping"] == {"partner": 0, "balance": 9} and [i["code"] for i in b["summary"]["issues"]] == ["partner_match"]
    post(w, b)
    r = report(w.exe, w)
    assert row(r, "position", "customer_advances") == ["131570.60", "0.00"]
    assert row(r, "position", "receivables")[0] == "2475100.00"  # 2,600,000 less the allowance of 124,900
    assert row(r, "position", "total_assets")[0] == row(r, "position", "total_equity_liabilities")[0]
    assert row(r, "cash_flows", "cash_end")[0] == "1771266.25"

    s = upload(w.acc, w.path, ledger([("مورد أ", -2000000), ("هيئة الزكاة والضريبة", 184747.70)], -1815252.30), "supplier_balances")
    post(w, map_file(w.acc, w.path, s, period_id=w.december["id"]))
    r = report(w.exe, w)
    assert row(r, "position", "supplier_advances")[0] == "184747.70" and any(i["code"] == "st_tax_partner" for i in r["issues"])
    query = {"kind": "supplier_balances", "end": "2025-12-31"}
    [tax] = w.acc("GET", f"{w.path}/partner-balances", params=query)["opposite"]
    assert tax["suggested"] == "tax_receivable" and not tax["confirmed"]
    place = {"kind": "supplier_balances", "names": [tax["name"]], "line": "tax_receivable"}
    w.acc("PUT", f"{w.path}/partner-balances/placement", json=place)
    assert code(w.acc("PUT", f"{w.path}/partner-balances/placement", 422, json=place | {"line": "revenue_gross"})) == "line_not_allowed"
    r = report(w.exe, w)
    assert row(r, "position", "tax_receivable")[0] == "184747.70" and not any(i["code"] == "st_tax_partner" for i in r["issues"])

    # A later list that disagrees with the ledger replaces the first, but is not used in the statements
    again = map_file(w.acc, w.path, upload(w.acc, w.path, ledger([("مؤسسة ب", -5)], -5), "customer_balances"), period_id=w.december["id"])
    assert again["replaces"] and again["summary"]["issues"][0]["code"] == "partner_mismatch"
    w.acc("POST", f"{w.path}/imports/{again['id']}/submit")
    url = f"{w.path}/imports/{again['id']}/approve"
    assert code(w.mgr("POST", url, 409, json={})) == "replace_required"
    w.mgr("POST", url, json={"replace": True, "reason": "corrected list"})
    r = report(w.exe, w)
    assert any(i["code"] == "st_gap_customer_balances" for i in r["issues"])
    assert not any(x["key"] == "customer_advances" for x in r["statements"]["position"]["rows"])


@pytest.mark.parametrize("kind", ["customer_balances", "supplier_balances"])
@pytest.mark.parametrize("lang", ["ar", "en"])
def test_partner_template_comes_back_in(books, kind, lang):
    w = books
    wb = load_workbook(io.BytesIO(w.acc("GET", f"{w.path}/imports/templates/{kind}", params={"lang": lang}).content))
    ws = wb.worksheets[0]
    ws["A2"], ws["B2"], ws["A3"], ws["C3"] = "اسم أول", 70, "اسم ثان", 30.5
    b = map_file(w.acc, w.path, upload(w.acc, w.path, save(wb), kind), period_id=w.december["id"])
    assert b["mapping"] == {"partner": 0, "balance_debit": 1, "balance_credit": 2} and b["summary"]["accounts"] == 2
    assert b["summary"]["totals"]["closing"] == {"debit": "70.00", "credit": "30.50", "difference": "39.50"}


def test_entries_are_documented_and_cancelled_not_deleted(books):
    w = books
    confirm_lines(w, **CHOICES)
    url = f"{w.path}/statement-entries"
    move = {"kind": "reclass", "as_of": "2025-12-31", "amount": "300000", "from_line": "loans_non_current", "to_line": "loans_current", "reason": "due in 2026"}
    assert code(w.acc("POST", url, 422, json=move | {"to_line": "cash"})) == "entry_lines"
    assert code(w.acc("POST", url, 422, json=move | {"amount": "0"})) == "entry_amount"
    assert code(w.acc("POST", url, 422, json={"kind": "dividends", "as_of": "2031-01-01", "amount": "5", "reason": "wrong year"})) == "entry_date"
    assert code(w.exe("POST", url, 403, json=move)) == "forbidden"
    e = w.acc("POST", url, 201, json=move)
    r = report(w.exe, w)
    assert row(r, "position", "loans_current") == ["300000.00", "0.00"] and row(r, "position", "loans_non_current")[0] == "600000.00"
    assert row(r, "cash_flows", "cf_loans")[0] == "-300000.00"
    w.acc("POST", f"{url}/{e['id']}/cancel", json={"reason": "entered twice"})
    assert row(report(w.exe, w), "position", "loans_non_current")[0] == "900000.00"
    [kept] = w.aud("GET", url)
    assert kept["cancelled_at"]
    assert code(w.acc("POST", f"{url}/{e['id']}/cancel", 409, json={"reason": "again"})) == "entry_cancelled"


def test_answers_about_cash(books):
    """Made-up answers for the fictional company, whose additions are 215,000 and whose loan fell by 300,000."""
    w = books
    confirm_lines(w, **CHOICES)
    url, end, before = f"{w.path}/statement-answers", "2025-12-31", "2024-12-31"
    owed = lambda day, amount, line="trade_payables": {"kind": "asset_payables", "as_of": day, "amount": amount, "line": line}
    put = lambda *a, expect=200, api=None: (api or w.acc)("PUT", url, expect, json={"answers": list(a), "reason": "made-up"})
    flow = {"kind": "loans_received", "starts": "2025-01-01", "as_of": end, "amount": "200000"}
    assert code(put(owed(end, "5", "revenue_gross"), expect=422)) == "line_not_allowed"
    assert code(put(flow | {"starts": None}, expect=422)) == "entry_date"
    assert code(put(owed(end, "-5"), expect=422)) == "invalid_input"
    assert code(put(flow, expect=403, api=w.exe)) == "forbidden"

    asked = {q["kind"]: q for q in report(w.exe, w)["questions"] if q["column"] == 0}
    assert asked["asset_payables"]["hint"] == "215000.00" and asked["asset_payables"]["needed"]
    assert [f["as_of"] for f in asked["asset_payables"]["fields"]] == [before, end]
    plain = report(w.exe, w)
    # One date alone changes nothing and is still asked for
    put(owed(end, "50000"))
    r = report(w.exe, w)
    assert row(r, "cash_flows", "cf_capex")[0] == "-215000.00" and any(i["code"] == "st_ask_asset_payables" for i in r["issues"])
    due = lambda day, amount: {"kind": "loans_due", "as_of": day, "amount": amount}
    assert put(owed(before, "0"), flow, due(end, "300000"), due(before, "300000"))["changed"] == 4
    r = report(w.exe, w)
    assert not [i for i in r["issues"] if i["code"].startswith("st_ask")]
    assert row(r, "cash_flows", "cf_capex")[0] == "-165000.00"
    assert row(r, "cash_flows", "cf_loans_received")[0] == "200000.00" and row(r, "cash_flows", "cf_loans_repaid")[0] == "-500000.00"
    assert row(r, "position", "loans_current") == ["300000.00", "300000.00"] and row(r, "position", "loans_non_current") == ["600000.00", "900000.00"]
    for key in ("cash_change", "cash_end"):
        assert row(r, "cash_flows", key) == row(plain, "cash_flows", key)

    # The same answer again changes nothing; a new one keeps the old on record; null takes it back
    assert put(flow)["changed"] == 0
    put(due(end, "2000000"), owed(end, "9000000"))
    r = report(w.exe, w)
    assert {"st_over_due", "st_over_line"} <= {i["code"] for i in r["issues"]} and not any(x["key"] == "loans_current" and x["values"][0] != "0.00" for x in r["statements"]["position"]["rows"])
    assert w.exe("GET", f"{w.path}/statements/file", params={"start": "2025-01-01", "end": end}).status_code == 200
    put(due(end, None), owed(end, None))
    kept = [e for e in w.aud("GET", f"{w.path}/statement-entries") if e["kind"] == "loans_due" and e["as_of"] == end]
    assert len(kept) == 2 and all(e["cancelled_at"] for e in kept)
    assert w.exe("GET", f"{w.path}/analysis", params={"start": "2025-01-01", "end": end})["cash"]


@pytest.mark.parametrize("lang", ["ar", "en"])
def test_file_shows_what_each_figure_is_made_of(books, lang):
    w = books
    confirm_lines(w, **CHOICES)
    b = upload(w.acc, w.path, ledger([("مؤسسة أ", 2600000), ("مؤسسة ب", -131570.60)], 2468429.40), "customer_balances")
    post(w, map_file(w.acc, w.path, b, period_id=w.december["id"]))
    answers = [{"kind": "asset_payables", "as_of": d, "amount": a, "line": "accruals"} for d, a in (("2024-12-31", "0"), ("2025-12-31", "50000"))]
    w.acc("PUT", f"{w.path}/statement-answers", json={"answers": answers, "reason": "=1+1 made-up"})
    content = w.exe("GET", f"{w.path}/statements/file", params={"start": "2025-01-01", "end": "2025-12-31", "lang": lang}).content
    wb, live = load_workbook(io.BytesIO(content), data_only=True), load_workbook(io.BytesIO(content))
    mark, agrees = ("تفصيل ", "مطابق") if lang == "ar" else (" - detail", "Agrees")
    sheets = [ws for ws in wb if mark in ws.title and "ربط" not in ws.title]
    assert len(sheets) == 4
    figures: list[list[float]] = []  # the figure of each line, then what is left after taking its items away
    for ws in sheets:
        for r in ws.iter_rows(min_row=8):
            if live[ws.title].cell(r[0].row, 4).data_type == "f":
                figures.append([float(r[3].value), float(r[3].value)])
                assert len(r) == 5 or r[5].value == agrees, (ws.title, r[0].row)  # equity has no such column
            elif figures and isinstance(r[3].value, int | float):
                figures[-1][1] -= r[3].value
    assert len(figures) > 30 and all(left == pytest.approx(0, abs=0.001) for _, left in figures)
    words = [str(c.value) for ws in sheets for r in ws.iter_rows() for c in r]
    assert any("=1+1 made-up" in x for x in words) and any(("عملاء أرصدتهم دائنة" if lang == "ar" else "Customers with credit") in x for x in words)
    linked = wb["ربط الحسابات بالقوائم" if lang == "ar" else "Accounts to statements"]
    assert sum(1 for r in linked.iter_rows(min_col=2, max_col=2, values_only=True) if str(r[0]).isdigit()) == 22


def simple_tb(sales: int, opening_cash=100, opening_equity=-100) -> bytes:
    """Year-to-date trial balance of a company that sells for cash."""
    wb = Workbook()
    ws = wb.active
    ws.append(["رقم الحساب", "اسم الحساب", "رصيد افتتاحي", "حركة مدين", "حركة دائن", "رصيد ختامي"])
    ws.append(["1101", "الصندوق", opening_cash, sales, 0, opening_cash + sales])
    ws.append(["3201", "أرباح مبقاة", opening_equity, 0, 0, opening_equity])
    ws.append(["4101", "المبيعات", 0, 0, sales, -sales])
    return save(wb)


def test_periods_comparatives_and_missing_months(world):
    w = world
    this_year = {p["end_date"]: p for p in year(w, "2026-01-01")}
    last_year = {p["end_date"]: p for p in next(y for y in [*_years(w, "2025-01-01")] if y["name"] == "2025")["periods"]}
    post_chart(w)
    for day, sales in (("2026-03-31", 1000), ("2026-06-30", 2500)):
        post(w, map_file(w.acc, w.path, upload(w.acc, w.path, simple_tb(sales, 900, -900)), period_id=this_year[day]["id"], movement_scope="ytd"))
    for day, sales in (("2025-03-31", 400), ("2025-06-30", 700)):
        post(w, map_file(w.acc, w.path, upload(w.acc, w.path, simple_tb(sales)), period_id=last_year[day]["id"], movement_scope="ytd"))
    confirm_lines(w, a1101="cash", a3201="retained_earnings", a4101="revenue_gross")

    options = {(y["year"], p["kind"], p["number"]): p["missing"] for y in w.exe("GET", f"{w.path}/statements/periods") for p in y["periods"]}
    assert options["2026", "half", 1] == options["2026", "quarter", 1] == options["2026", "quarter", 2] == []
    assert options["2026", "annual", 1] == ["2026-12-31"] and options["2026", "month", 6] == ["2026-05-31"]

    r = report(w.exe, w, "2026-04-01", "2026-06-30")
    assert row(r, "profit", "revenue") == ["1500.00", "300.00", "2500.00"]  # quarter, same quarter last year, year to date
    assert row(r, "cash_flows", "cash_start") == ["1900.00", "500.00"] and row(r, "cash_flows", "cash_end") == ["3400.00", "800.00"]
    assert r["statements"]["equity"]["tables"][0]["rows"][0]["value"] == "1900.00"  # includes the first quarter's profit
    assert row(r, "position", "cash") == ["3400.00", "900.00"] and r["compare_day"] == "2025-12-31"
    assert r["final"], r["issues"]
    r = report(w.exe, w, "2026-01-01", "2026-06-30", compare="last_year")
    assert row(r, "position", "cash") == ["3400.00", "800.00"] and row(r, "profit", "revenue") == ["2500.00", "700.00"]
    # Sales alone, without the trial balance of the month before, cannot give one month
    assert report(w.exe, w, "2026-06-01", "2026-06-30")["statements"]["profit"]["available"][0] is False


def _years(w, start):
    w.mgr("POST", f"{w.path}/fiscal-years", 201, json={"name": start[:4], "start_date": start})
    return w.mgr("GET", f"{w.path}/fiscal-years")


def test_a_line_on_the_wrong_side_is_pointed_out(books):
    w = books
    confirm_lines(w, **CHOICES | {"a1102": "inventory_cost", "a1202": "prepayments"})  # an allowance as an ordinary asset
    [found] = [i["params"] for i in report(w.exe, w)["issues"] if i["code"] == "st_reversed" and i["params"]["day"] == "2025-12-31"]
    assert found["balance"].startswith("-") and found["name_en"] == "Prepayments and other receivables"
    params = {"start": "2025-01-01", "end": "2025-12-31", "lang": "en"}
    assert w.exe("GET", f"{w.path}/statements/file", params=params).status_code == 200


def test_posted_partner_lines_cannot_change(books):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from app.db import get_engine

    w = books
    post(w, map_file(w.acc, w.path, upload(w.acc, w.path, ledger([("اسم", 5)], 5), "customer_balances"), period_id=w.december["id"]))
    with pytest.raises(DBAPIError, match="append-only"), get_engine().begin() as c:
        c.execute(text("UPDATE partner_balance_lines SET balance = 0"))


