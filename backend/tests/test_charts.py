"""One small chart in the layouts different systems export. Layouts follow the systems' own column names; every account
is fictional."""

import io
from pathlib import Path

import pytest
from openpyxl import load_workbook

from app.engine import chart, classes
from app.engine.lines import LINES
from app.engine.lines import read as read_line
from app.engine.trial_balance import SourceRow
from app.importing import templates
from app.importing.columns import find_header, headers, likely_sheet, suggest
from app.importing.reader import read_file

from .test_flow import code, map_file, ready, upload, year

KIND = "chart_of_accounts"


def read(rows, choices=None, existing=None):
    """What the app makes of a file when the user accepts every suggested column."""
    width = max(map(len, rows))
    rows = [[str(c if c is not None else "") for c in r] + [""] * (width - len(r)) for r in rows]
    at, height = find_header(rows, KIND)
    data = rows[at - 1 + height :]
    mapping, _ = suggest(KIND, headers(rows, at, height), data)
    source = [SourceRow(at + height + i, {f: r[c] for f, c in mapping.items()}, r) for i, r in enumerate(data)]
    return mapping, chart.Chart(source, existing or {}, set(mapping), choices)


def tree(c):
    lines, issues, batch = c.validate()
    errors = [i for v in issues.values() for i in v if i["severity"] == "error"]
    assert not errors and not batch, errors
    return {ln.code: (ln.name, classes.Class(ln.type, ln.section, ln.is_contra).key, ln.parent_code) for ln in lines}


def test_odoo():
    m, c = read([
        ["Code", "Account Name", "Type", "Allow Reconciliation", "Account Currency", "Company"],
        ["101001", "Cash", "Bank and Cash", "FALSE", "", "Palm"], ["102011", "Customers", "Receivable", "TRUE", "", "Palm"],
        ["106001", "Vehicles", "Fixed Assets", "FALSE", "", "Palm"], ["106002", "Accumulated Depreciation", "Fixed Assets", "FALSE", "", "Palm"],
        ["201002", "Suppliers", "Payable", "TRUE", "", "Palm"], ["301000", "Capital", "Equity", "FALSE", "", "Palm"],
        ["500001", "Sales", "Income", "FALSE", "", "Palm"], ["400001", "Cost", "Cost of Revenue", "FALSE", "", "Palm"],
        ["400051", "Depreciation", "Depreciation", "FALSE", "", "Palm"],
    ])  # fmt: skip
    assert m == {"code": 0, "name_en": 1, "type": 2}
    t = tree(c)
    assert t["101001"] == ("Cash", "asset_current", None) and t["106002"][1] == "asset_non_current_contra"
    assert t["201002"][1] == "liability_current" and t["301000"][1] == "equity" and t["400001"][1] == "expense_cost_of_sales"
    # "Income" and "Depreciation" do not say which part of the statement: the user is asked
    assert t["400051"][1] == "expense"
    assert [(g["key"], g["suggested"]) for g in c.groups()] == [("p:expense:40005", "expense_admin")]


ODOO_19 = [
    ["Code", "Account Name", "Type", "Allow Reconciliation", "Account Currency", "Companies", "Group", "Internal Group"],
    ["1301001", "الصندوق", "Bank and Cash", "FALSE", "", "Palm", "1301 النقدية", "Asset"],
    ["2407003", "مخصص خسائر ائتمانية متوقعة", "Current Liabilities", "FALSE", "", "Palm", "2407 مخصصات", "Liability"],
    ["24070031", "مخصص مكافأة نهاية الخدمة", "Current Liabilities", "FALSE", "", "Palm", "2407 مخصصات", "Liability"],
    ["6100001", "رواتب", "Expenses", "FALSE", "", "Palm", "6100 مصروفات إدارية و عمومية", "Expense"],
    ["6200001", "مصاريف الدعاية", "Expenses", "FALSE", "", "Palm", "6200 مصروفات تشغيلية", "Expense"],
    ["6200002", "مصاريف متفرقة", "Expenses", "FALSE", "", "Palm", "6200 مصروفات تشغيلية", "Expense"],
    ["6300001", "عمولات", "Expenses", "FALSE", "", "Palm", "6300 مصروفات تسويقية", "Expense"],
]  # fmt: skip


def test_odoo_groups_give_the_function_of_an_expense():
    m, c = read(ODOO_19)
    assert m == {"code": 0, "name_ar": 1, "type": 2, "group": 6}
    t = tree(c)
    assert t["6100001"][1:] == ("expense_admin", None) and t["6300001"][1] == "expense_selling" and t["6200001"][1] == "expense"
    assert t["24070031"][2] is None, "a number that merely starts like another is not under it"
    assert c.by_code["6100001"].group_name == "6100 مصروفات إدارية و عمومية"
    open_ = {g["key"]: g for g in c.groups()}
    key = next(k for k in open_ if k.startswith("g:"))
    assert open_[key]["count"] == 2 and len(open_) == 3
    _, c = read(ODOO_19, {key: "expense_admin", "a:6200001": "expense_selling"})
    assert (tree(c)["6200001"][1], tree(c)["6200002"][1]) == ("expense_selling", "expense_admin")


def test_a_class_that_contradicts_the_name_is_reported_and_changes_only_when_confirmed():
    _, c = read(ODOO_19)
    assert tree(c)["2407003"][1] == "liability_current" and c.issues[3][0]["code"] == "class_doubt"
    doubts = {g["key"]: (g["file"], g["suggested"]) for g in c.groups() if g["file"]}
    assert doubts == {"a:2407003": ("liability_current", "asset_current_contra"), "a:24070031": ("liability_current", "liability_non_current")}
    _, c = read(ODOO_19, {"a:2407003": "asset_current_contra", "a:24070031": "liability_current"})
    t = tree(c)
    assert t["2407003"][1] == "asset_current_contra" and t["24070031"][1] == "liability_current"
    assert not any(i["code"] == "class_doubt" for v in c.issues.values() for i in v)


def test_erpnext_parent_by_name():
    m, c = read([
        ["Account Name", "Parent Account", "Account Number", "Is Group", "Account Type", "Root Type", "Account Currency"],
        ["Assets", "", "1000", 1, "", "Asset", "SAR"], ["Current Assets", "Assets", "1100", 1, "", "Asset", "SAR"],
        ["Bank Accounts", "Current Assets", "1200", 1, "Bank", "Asset", "SAR"], ["Rajhi", "Bank Accounts", "1201", 0, "Bank", "Asset", "SAR"],
        ["Income", "", "4000", 1, "", "Income", "SAR"], ["Sales", "Income", "4110", 0, "", "Income", "SAR"],
    ])  # fmt: skip
    assert m == {"code": 2, "name_en": 0, "type": 5, "parent_code": 1}
    t = tree(c)
    assert t["1201"] == ("Rajhi", "asset_current", "1200") and t["4110"] == ("Sales", "income_revenue", "4000")


def test_zoho_ignores_internal_ids_and_quickbooks_and_business_central():
    m, c = read([
        ["Account ID", "Account Name", "Account Code", "Description", "Account Type", "Parent Account"],
        ["460000000000361", "Petty Cash", "1001", "", "Cash", ""], ["460000000000376", "Furniture", "1501", "Desks", "Fixed Asset", ""],
        ["460000000000388", "Sales", "4001", "", "Income", ""],
    ])  # fmt: skip
    assert m["code"] == 2 and m["name_en"] == 1 and m["type"] == 4
    assert tree(c)["1501"][1] == "asset_non_current"
    m, c = read([["Account #", "Account", "Type", "Description", "Balance Total"], ["1000", "Checking", "Bank", "", "12.5"], ["2000", "A/P", "Accounts payable (A/P)", "", ""]])
    assert m == {"code": 0, "name_en": 1, "type": 2} and tree(c)["2000"][1] == "liability_current"
    m, c = read([
        ["No.", "Name", "Income/Balance", "Account Category", "Account Subcategory", "Account Type", "Balance"],
        ["1000", "BALANCE SHEET", "Balance Sheet", "Assets", "", "Heading", ""], ["1110", "Till", "Balance Sheet", "Assets", "Cash", "Posting", "5"],
        ["6110", "Shop sales", "Income Statement", "Income", "Sales", "Posting", "5"],
    ])  # fmt: skip
    assert m["code"] == 0 and m["name_en"] == 1 and m["type"] in (3, 4)
    tree(c)


def test_arabic_system_with_zero_parent_nature_and_main_or_sub():
    m, c = read([
        ["شركة النخيل (تجريبية)"], ["دليل الحسابات"], [],
        ["م", "رقم الحساب", "اسم الحساب", "الاسم الأجنبي", "رقم الحساب الرئيسي", "نوع الحساب", "طبيعة الحساب", "المستوى", "الرصيد"],
        [1, "1", "الأصول", "Assets", "0", "رئيسي", "مدين", 1, ""], [2, "11", "الأصول المتداولة", "Current", "1", "رئيسي", "مدين", 2, ""],
        [3, "1101", "الصندوق", "Till", "11", "فرعي", "مدين", 3, "5"], [4, "2", "الخصوم", "", "0", "رئيسي", "دائن", 1, ""],
        [5, "21", "حقوق الملكية", "", "2", "رئيسي", "دائن", 2, ""], [6, "2101", "رأس المال", "", "21", "فرعي", "دائن", 3, ""],
        [7, "22", "خصوم أخرى", "", "2", "رئيسي", "دائن", 2, ""], [8, "2201", "تأمينات للغير", "", "22", "فرعي", "دائن", 3, ""],
    ])  # fmt: skip
    assert m == {"code": 1, "name_ar": 2, "name_en": 3, "parent_code": 4, "level": 7}
    t = tree(c)
    assert t["1101"] == ("الصندوق", "asset_current", "11")
    assert t["2101"][1] == "equity", "equity kept under liabilities stays equity"
    assert t["2201"][1] == "liability"
    assert [(g["key"], g["count"]) for g in c.groups()] == [("a:22", 1)]


def test_numbering_or_level_alone_gives_the_tree():
    rows = [["رمز الحساب", "الوصف"], ["1", "الأصول"], ["11", "الأصول المتداولة"], ["1101", "النقد"], ["110101", "خزينة الفرع"], ["12", "أصول ثابتة"], ["1201", "سيارات"]]
    m, c = read(rows)
    assert m == {"code": 0, "name_ar": 1}
    assert tree(c)["110101"] == ("خزينة الفرع", "asset_current", "1101") and tree(read(rows)[1])["1201"][1] == "asset_non_current"
    _, c = read([["Code", "Name"], ["1", "Assets"], ["1.1", "Current assets"], ["1.1.10", "Till"], ["1.10", "Fixed assets"], ["1.10.1", "Vans"]])
    assert tree(c)["1.10.1"] == ("Vans", "asset_non_current", "1.10") and tree(c)["1.10"][2] == "1"
    m, c = read([["Level", "Account code", "Name"], [1, "1000", "Assets"], [2, "1100", "Current assets"], [3, "1110", "Till"], [2, "1500", "Fixed assets"], [3, "1510", "Vans"]])
    assert tree(c)["1510"] == ("Vans", "asset_non_current", "1500")


def test_code_and_name_in_one_cell_headings_and_repeated_titles():
    m, c = read([["الحساب"], ["1 - الأصول"], ["1101 - بنك الراجحي"], ["1102 - محل 24"], ["الحساب"]])
    assert m == {"code_name": 0}
    c.validate()
    assert [(ln.code, ln.name_ar) for ln in c.lines] == [("1", "الأصول"), ("1101", "بنك الراجحي"), ("1102", "محل 24")]
    _, c = read([["Account code", "Account name"], ["", "Current assets"], ["7001", "Till"], ["", "Equity"], ["7900", "Capital A"], ["Account code", "Account name"]])
    assert {k: v[1] for k, v in tree(c).items()} == {"7001": "asset_current", "7900": "equity"}


def test_file_without_titles():
    m, c = read([["1101", "مدينون متنوعون"], ["1102", "حساب رمزي"], ["2101", "موردون محليون"]])
    assert m == {"code": 0, "name_ar": 1} and len(tree(c)) == 3


@pytest.mark.parametrize("text,pair", [
    ("1101 - Cash", ("1101", "Cash")), ("1101-النقد", ("1101", "النقد")), ("[1101] Cash", ("1101", "Cash")), ("1101 Cash", ("1101", "Cash")),
    ("النقد (1101)", ("1101", "النقد")), ("Cash - 1.1.01", ("1.1.01", "Cash")), ("Cash", None), ("1101", None), ("Shop 24", None),
])  # fmt: skip
def test_split_code_name(text, pair):
    assert chart.split_code_name(text) == pair


def test_one_answer_settles_a_group_and_the_rest_stays_open():
    rows = [["رقم الحساب", "اسم الحساب", "نوع الحساب", "الحساب الأب"], ["1", "الأصول", "أصول", ""], ["11", "أصول النقدية", "أصول", "1"],
            ["1101", "صندوق", "أصول", "11"], ["1102", "بنك الراجحي", "أصول", "11"], ["12", "أصول التشغيل", "أصول", "1"], ["1201", "سيارات", "أصول", "12"], ["1202", "مجمع استهلاك سيارات", "أصول", "12"]]  # fmt: skip
    _, c = read(rows)
    assert {k: v[1] for k, v in tree(c).items() if len(k) == 4} == {"1101": "asset", "1102": "asset", "1201": "asset", "1202": "asset_contra"}
    assert [(g["key"], g["count"], g["suggested"], g["settled"]) for g in c.groups()] == [("a:11", 2, "asset_current", False), ("a:12", 2, "asset_non_current", False)]
    _, c = read(rows, {"a:12": "asset_non_current"})
    t = tree(c)
    assert t["1201"][1] == "asset_non_current" and t["1202"][1] == "asset_non_current_contra" and t["1101"][1] == "asset"
    assert [g["settled"] for g in c.groups()] == [False, True], "a settled group stays listed so the answer can be changed"
    _, c = read(rows, {"a:12": "liability_current", "a:1101": "asset_current"})
    assert tree(c)["1201"][1] == "asset", "an answer for a group never overrides the type written in the file"
    assert tree(c)["1101"][1] == "asset_current"


def test_flat_file_is_settled_by_runs_of_codes():
    rows = [["Code", "Name"], *[[f"11{i:02}", f"Item {i}"] for i in range(30)], *[[f"21{i:02}", f"Thing {i}"] for i in range(20)]]
    _, c = read(rows)
    assert [(g["key"], g["count"]) for g in c.groups()] == [("p::11", 30), ("p::21", 20)]
    _, c = read(rows, {"p::11": "asset_current", "p::21": "equity"})
    assert tree(c)["1105"][1] == "asset_current" and tree(c)["2105"][1] == "equity"


def test_suggestions_stay_within_the_known_type():
    s = classes.suggest
    assert s(["دفعات مقدمة من العملاء"], None) == "liability_current" and s(["دفعات مقدمة للموردين"], None) == "asset_current"
    assert s(["مجمع استهلاك المباني"], "asset") == "asset_non_current_contra" and s(["مصروف استهلاك المباني"], None) == "expense_admin"
    assert s(["أصول غير متداولة أخرى"], None) == "asset_non_current" and s(["قرض طويل الأجل"], "liability") == "liability_non_current"
    assert s(["كلام آخر"], None) is None and s(["بنك الراجحي"], "equity") is None


@pytest.mark.parametrize("lang", ["ar", "en"])
def test_every_template_label_reads_back(lang):
    for key, pair in templates.LABELS.items():
        assert classes.exact(pair[lang == "en"]).key == key


def fill(content, rows):
    """Write accounts into the first free line under the given groups."""
    wb = load_workbook(io.BytesIO(content))
    ws = wb.worksheets[0]
    for group, values in rows:
        at = next(r for r in range(2, ws.max_row + 1) if ws.cell(r, 1).value == group) + 1
        while ws.cell(at, 1).value:
            at += 1
        for c, v in enumerate(values, 1):
            ws.cell(at, c).value = v
    f = io.BytesIO()
    wb.save(f)
    return f.getvalue()


@pytest.mark.parametrize("lang", ["ar", "en"])
def test_chart_template_round_trip(world, lang):
    w = world
    r = w.acc("GET", f"{w.path}/imports/templates/{KIND}?lang={lang}")
    content = fill(r.content, [("111", [1111, "بنك الراجحي", "Rajhi"]), ("122", ["1221", "مجمع استهلاك السيارات", "Vans"]), ("212", ["2121", "عربون عملاء", "Deposits"])])  # fmt: skip
    b = map_file(w.acc, w.path, upload(w.acc, w.path, content, KIND))
    s = b["summary"]
    assert (s["errors"], s["warnings"], s["accounts"]) == (0, 0, len(templates.GROUPS) + 3), s
    assert w.acc("GET", f"{w.path}/imports/{b['id']}/groups") == []
    w.acc("POST", f"{w.path}/imports/{b['id']}/submit")
    w.mgr("POST", f"{w.path}/imports/{b['id']}/approve", json={})
    got = {a["code"]: a for a in w.acc("GET", f"{w.path}/accounts")}
    assert (got["1111"]["section"], got["1111"]["parent_code"], got["1111"]["is_contra"]) == ("asset_current", "111", False)
    assert (got["1221"]["section"], got["1221"]["is_contra"]) == ("asset_non_current", True)
    lines = {a["code"]: a for a in w.acc("GET", f"{w.path}/statement-lines")["accounts"]}
    assert (lines["1111"]["line"], lines["1221"]["line"], lines["2121"]["line"]) == ("cash", "ppe_depreciation", "customer_advances")
    assert all(a["line"] for a in lines.values()), "a filled-in template leaves nothing to link"
    assert got["2121"]["section"] == "liability_current" and not any(a["unclassified"] for a in got.values())
    assert w.mgr("GET", f"{w.path}/overview")["unclassified"] == 0


def test_trial_balance_template_lists_posting_accounts(world):
    w = world
    december = year(w)[-1]
    from .test_flow import post_chart

    post_chart(w)
    r = w.acc("GET", f"{w.path}/imports/templates/trial_balance")
    wb = load_workbook(io.BytesIO(r.content))
    ws = wb.worksheets[0]
    codes = [c.value for c in ws["A"][1:]]
    assert len(codes) == 22 and "1" not in codes and "1101" in codes
    ws.cell(codes.index("1101") + 2, 7).value = 500.25
    ws.cell(codes.index("3101") + 2, 8).value = 500.25
    f = io.BytesIO()
    wb.save(f)
    b = map_file(w.acc, w.path, upload(w.acc, w.path, f.getvalue()), period_id=december["id"], movement_scope="ytd")
    assert set(b["mapping"]) == {"code", "name", "closing_debit", "closing_credit"}, "blank groups are left out"
    assert b["summary"]["errors"] == 0 and b["summary"]["totals"]["closing"]["debit"] == "500.25"
    # the executive role imports nothing, so it gets no template
    w.exe("GET", f"{w.path}/imports/templates/trial_balance", 403)


def test_confirming_groups_through_the_api(world):
    w = world
    from .workbooks import chart as workbook

    b = map_file(w.acc, w.path, upload(w.acc, w.path, workbook(), KIND))
    url = f"{w.path}/imports/{b['id']}"
    groups = w.acc("GET", f"{url}/groups")
    assert sum(g["count"] for g in groups) == 16 and all(g["type"] for g in groups)
    assert code(w.acc("PUT", f"{url}/choices", 422, json={"choices": {"a:1": "nonsense"}})) == "class_invalid"
    w.aud("PUT", f"{url}/choices", 403, json={"choices": {"a:1": "asset"}})
    answers = {a["key"]: a["suggested"] for g in groups for a in g["accounts"]}
    assert answers["a:1101"] == "asset_current" and answers["a:1502"] == "asset_non_current_contra" and all(answers.values()), answers
    b = w.acc("PUT", f"{url}/choices", json={"choices": answers})
    assert b["summary"]["warnings"] == 0 and b["summary"]["types"]["asset"] == 9
    w.acc("PUT", f"{url}/choices", json={"choices": {"a:1101": None}})
    assert w.acc("GET", url)["summary"]["row_issue_counts"]["section_missing"] == 1
    assert any(e["action"] == "import.classify" for e in w.mgr("GET", f"{w.path}/audit-log"))
    # a trial balance has nothing to classify
    december = year(w)[-1]
    t = ready(w, december)
    assert w.acc("GET", f"{w.path}/imports/{t['id']}/groups") == []


@pytest.mark.parametrize("lang", ["ar", "en"])
def test_a_line_chosen_in_the_template_list_wins(world, lang):
    w = world
    r = w.acc("GET", f"{w.path}/imports/templates/{KIND}?lang={lang}")
    wb = load_workbook(io.BytesIO(r.content))
    options = {c.value for c in wb["_"]["B"] if c.value}
    assert options == {getattr(x, lang) for x in LINES.values()} and all(read_line(o) for o in options)
    x = LINES["admin_depreciation"]
    rows = [("53", [5301, "استهلاك", "Depreciation", None, getattr(x, lang)]), ("53", [5302, "حساب", "Item", None, "???"]), ("53", [5303, "حساب ب", "Item B", None, LINES["cash"].ar])]
    content = fill(r.content, rows)
    b = map_file(w.acc, w.path, upload(w.acc, w.path, content, KIND))
    counts = b["summary"]["row_issue_counts"]
    assert counts["line_unknown"] == 1 and counts["line_not_allowed"] == 1 and b["summary"]["errors"] == 0
    got = {a["code"]: a for a in w.acc("GET", f"{w.path}/imports/{b['id']}/lines")["accounts"]}
    assert got["5301"]["line"] == "admin_depreciation" and got["5302"]["line"] is None and got["5302"]["suggested"] == "admin_expenses"


def test_lines_confirmed_during_the_import_leave_nothing_to_link(world):
    w = world
    from .workbooks import chart as workbook

    b = map_file(w.acc, w.path, upload(w.acc, w.path, workbook(), KIND))
    url = f"{w.path}/imports/{b['id']}"
    accounts = w.acc("GET", f"{url}/lines")["accounts"]
    assert len(accounts) == 22 and all(a["used"] and a["line"] is None for a in accounts)
    assert code(w.acc("PUT", f"{url}/choices", 422, json={"choices": {"l:1101": "admin_expenses"}})) == "line_not_allowed"
    assert code(w.acc("PUT", f"{url}/choices", 422, json={"choices": {"l:0000": "cash"}})) == "line_not_allowed"
    w.aud("PUT", f"{url}/choices", 403, json={"choices": {"l:1101": "cash"}})
    choices = {f"l:{a['code']}": a["suggested"] or "other_income_general" for a in accounts}
    b = w.acc("PUT", f"{url}/choices", json={"choices": choices | {"l:1101": "cash"}})
    assert not {"section_missing", "type_missing", "class_doubt"} & b["summary"]["row_issue_counts"].keys()
    assert w.acc("GET", f"{w.path}/statement-lines")["accounts"] == [], "nothing reaches the chart before approval"
    w.acc("POST", f"{url}/submit")
    w.mgr("POST", f"{url}/approve", json={})
    stored = {a["code"]: a for a in w.acc("GET", f"{w.path}/statement-lines")["accounts"]}
    assert all(a["line"] for a in stored.values()) and stored["1101"]["section"] == "asset_current"
    assert w.mgr("GET", f"{w.path}/overview")["unclassified"] == 0


def test_a_later_import_can_add_lines_without_replacing_anything(world):
    w = world
    from .test_flow import post_chart
    from .workbooks import chart as workbook

    post_chart(w)
    for line, expect in (("cash", 200), ("prepayments", 409)):
        b = map_file(w.acc, w.path, upload(w.acc, w.path, workbook(), KIND))
        url = f"{w.path}/imports/{b['id']}"
        w.acc("PUT", f"{url}/choices", json={"choices": {"l:1101": line}})
        w.acc("POST", f"{url}/submit")
        r = w.mgr("POST", f"{url}/approve", expect, json={"replace": True, "reason": "section"} if expect == 200 else {})
    assert code(r) == "replace_required"
    [cash] = [a for a in w.acc("GET", f"{w.path}/statement-lines")["accounts"] if a["code"] == "1101"]
    assert cash["line"] == "cash"


def test_suggestions_come_from_groups_and_neighbours():
    names = ["بنك الاختبار", "بنك التجربة", "بنك المثال", "حساب 771"]
    rows = [["Code", "Name", "Type"], *[[f"1103{i:02}", n, "Current assets"] for i, n in enumerate(names)], ["220101", "شخص أول", "Current liabilities"]]
    got = {a["code"]: a for a in read(rows)[1].placements()}
    assert got["110303"]["suggested"] == "cash" and got["220101"]["suggested"] is None
    rows = [["Code", "Name", "Type", "Group"], ["220101", "شخص أول", "Current liabilities", "2201 رواتب مستحقة"], ["110901", "مدى الفرع", "Current assets", ""],
            ["310", "احتياطي قانوني", "Equity", ""], ["311", "احتياطي عام", "Equity", ""], ["290", "مخصص خسائر ائتمانية", "Current liabilities", ""]]  # fmt: skip
    got = {a["code"]: a for a in read(rows)[1].placements()}
    assert [got[c]["suggested"] for c in ("220101", "110901", "310", "311", "290")] == ["accruals", "cash", "statutory_reserve", "other_reserves", "receivables_allowance"]
    assert got["290"]["differs"] and not got["220101"]["differs"] and got["220101"]["group"] == "2201 رواتب مستحقة"


def test_other_file_formats():
    page = '<html><head><title>x</title></head><body><table><tr><td colspan="2">دليل الحسابات</td></tr><tr><th>رقم الحساب</th><th>اسم الحساب</th></tr><tr><td>0011</td><td>نقد<br>وبنوك</td></tr></table></body></html>'
    assert read_file("x.xls", page.encode("cp1256"))[0].rows == [["دليل الحسابات", ""], ["رقم الحساب", "اسم الحساب"], ["0011", "نقد وبنوك"]]
    xml = '<?xml version="1.0"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet"><Worksheet ss:Name="C"><Table><Row><Cell><Data ss:Type="String">Code</Data></Cell><Cell ss:Index="3"><Data ss:Type="String">Name</Data></Cell></Row></Table></Worksheet></Workbook>'
    assert read_file("x.xls", xml.encode())[0].rows == [["Code", "", "Name"]]
    assert read_file("x.xls", b"Code\tName\n1\tCash\n")[0].rows == [["Code", "Name"], ["1", "Cash"]]
    old = read_file("chart.xls", (Path(__file__).parent / "files" / "chart.xls").read_bytes())
    sheet = likely_sheet(KIND, old)
    assert sheet.rows[0][:2] == ["رقم الحساب", "اسم الحساب"] and sheet.rows[6][0] == "1101" and len(sheet.rows) == 28
