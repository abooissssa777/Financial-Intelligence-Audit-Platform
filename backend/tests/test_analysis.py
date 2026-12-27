"""Ratios, comparisons and the analysis file. Every company, name and figure here is fictional."""

import io
from dataclasses import replace
from decimal import Decimal as D

import pytest
from openpyxl import load_workbook

from app.engine import analysis as an
from app.engine import statements as st

from .test_flow import code, map_file, upload, year
from .test_statements import CHOICES, _years, books, confirm_lines, ledger, post, post_chart, simple_tb, small  # noqa: F401


def measures(now, before=None, method=an.Method(), **extra):
    return {m["key"]: m for m in an.ratios(now, before, method, **extra)}


def small_column(method=an.Method(), days=365, months=12, **extra):
    p, m = small(**extra)
    return an.column(p, m, days, months, method)


# Worked out by hand from SMALL in test_statements.py. Start and end: assets 1,180 and 1,420, equity 920 and 1,028,
# net receivables 280 and 320, inventory 200 and 150, suppliers 250 and 270. Current assets 650, current liabilities 302.
BY_HAND = {
    "current_ratio": D(650) / 302, "quick_ratio": D(500) / 302, "cash_ratio": D(180) / 302, "working_capital": D(348),
    "gross_margin": D(350) / 9, "operating_margin": D(185) / 9, "net_margin": D(168) / 9,
    "roa": D(168) / 13, "roe": D(16800) / 974, "ebitda": D(305),
    "inventory_turnover": D(550) / 175, "receivables_turnover": D(3), "payables_turnover": D(550) / 260,
    "dio": D(175) / 550 * 365, "dso": D(300) / 900 * 365, "dpo": D(260) / 550 * 365,
    "ccc": (D(175) - 260) / 550 * 365 + D(300) / 900 * 365,
    "debt_ratio": D(39200) / 1420, "debt_to_equity": D(392) / 1028, "borrowings_to_equity": D(90) / 1028, "interest_coverage": D(37),
}  # fmt: skip


def test_every_ratio_by_hand():
    found = measures(small_column())
    assert set(found) == set(BY_HAND)
    for key, value in BY_HAND.items():
        assert round(found[key]["values"][0], 10) == round(value, 10), key
    assert round(found["ccc"]["values"][0], 10) == round(found["dio"]["values"][0] + found["dso"]["values"][0] - found["dpo"]["values"][0], 10)
    assert found["roa"]["formula"]["en"] == "Net profit ÷ total assets, on average balances"


def test_method_choices_change_only_what_they_name():
    half = {"days": 181, "months": 6}
    year_, yearly = measures(small_column()), measures(small_column(**half))
    for key in ("roa", "roe", "inventory_turnover", "receivables_turnover", "payables_turnover"):
        assert round(yearly[key]["values"][0], 10) == round(year_[key]["values"][0] * 2, 10), key
        assert "annualised" in [x["code"] for x in yearly[key]["limits"]] and "× 2" in yearly[key]["formula"]["en"]
    assert yearly["net_margin"]["values"] == year_["net_margin"]["values"]
    assert yearly["dso"]["values"][0] == D(300) / 900 * 181  # days follow the length of the period, never the factor

    as_is = an.Method(annualise=False)
    found = measures(small_column(as_is, **half), method=as_is)["roe"]
    assert found["values"][0] == year_["roe"]["values"][0] and found["limits"][0]["code"] == "not_annualised"
    closing = an.Method(average=False)
    found = measures(small_column(closing), method=closing)
    assert found["roa"]["values"][0] == D(16800) / 1420 and found["dso"]["values"][0] == D(320) / 900 * 365
    assert found["current_ratio"]["values"] == year_["current_ratio"]["values"]


def test_missing_figures_are_named_not_guessed():
    p, m = small()
    p.start = None
    no_start = an.column(p, m, 365, 12, an.Method())
    found = measures(no_start)["roa"]
    assert found["values"][0] == D(16800) / 1420 and "no_start" in [x["code"] for x in found["limits"]]
    assert found["parts"][1]["basis"] == "end" and "average" not in found["formula"]["en"]

    column = small_column()
    empty = replace(column, amounts=column.amounts | {"revenue": D(0), "finance_cost": D(0), "equity": D(-5), "current_liabilities": D(0)})
    found = measures(empty)
    for key, why in (("net_margin", "no_revenue"), ("dso", "no_revenue"), ("interest_coverage", "no_finance_cost"), ("debt_to_equity", "no_equity"), ("current_ratio", "no_current_liabilities")):
        assert found[key]["values"][0] is None and found[key]["status"] == "none" and found[key]["reading"] is None
        assert [x["code"] for x in found[key]["limits"]] == [why]


def test_a_partner_split_known_at_one_date_stays_out_of_the_average():
    p, m = small()
    p.end.reclasses = [st.Entry("customers", "customer_balances", D(-40), "receivables_gross", "customer_advances")]
    column = an.column(p, m, 365, 12, an.Method())
    assert column.amounts["receivables_base"] == 300 and column.unsplit  # as without the split
    assert column.amounts["current_assets"] == 690 and column.amounts["current_liabilities"] == 342
    found = measures(column, column, partners_differ=True)
    assert "unsplit" in [x["code"] for x in found["dso"]["limits"]] and "partners" in [x["code"] for x in found["current_ratio"]["limits"]]


def test_status_and_change():
    column = small_column()
    amounts = lambda **x: replace(column, amounts=column.amounts | {k: D(v) for k, v in x.items()})
    status = lambda now, before: {k: m["status"] for k, m in measures(now, before).items()}
    assert status(column, column)["net_margin"] == "steady"
    assert status(amounts(net_profit=190), column)["net_margin"] == "better"
    assert status(amounts(net_profit=140), column)["net_margin"] == "worse"
    assert status(amounts(net_profit=-1), column)["net_margin"] == "alarm"
    assert status(amounts(inventory_base=250), column)["dio"] == "worse"  # more days is worse
    assert status(amounts(payables_base=500), column)["dpo"] == "neutral"  # neither direction is good by itself
    assert status(amounts(current_assets=300), column)["current_ratio"] == "alarm"
    loss = measures(amounts(net_profit=-90), column)["net_margin"]
    assert loss["reading"]["value"] == 10 and "loss" in loss["reading"]["en"] and loss["change_pct"] is None
    assert an.change(D(120), D(100)) == (20, 20) and an.change(D(5), D(0)) == (5, None) and an.change(D(-50), D(-100)) == (50, 50)
    assert an.change(D(5), None) == (None, None)


def test_comparison_and_bridge():
    p, m = small()
    before = small()[0]
    before.end.accounts |= {"sales": D(-800), "customers": D(250), "wages": D(0), "cash": D(240)}  # 100 less sales, no wages
    rows = {r["key"]: r for r in an.comparison(st.profit_or_loss(p, m), st.profit_or_loss(before, m), "revenue")}
    assert rows["revenue"]["values"] == [900, 800] and rows["revenue"]["change_pct"] == D("12.5") and rows["revenue"]["shares"] == [100, 100]
    assert (rows["admin"]["values"], rows["admin"]["change"], rows["admin"]["change_pct"]) == ([-180, -120], -60, 50)  # expense grew by half
    assert rows["admin"]["shares"][0] == -20
    b = an.bridge(p, before, m)
    assert (b["before"], b["now"]) == (128, 168) and {s["key"]: s["effect"] for s in b["steps"]} == {"revenue": 100, "admin": -60}
    assert b["before"] + sum(s["effect"] for s in b["steps"]) == b["now"]
    assert an.bridge(p, None, m) is None

    # A row only one of the periods has is kept in its place, as zero for the other
    now, then = st.position(p.end, m), st.position(p.start, m)
    keys = [r["key"] for r in an.comparison(then, now, "total_assets")]
    assert keys.index("rou") == keys.index("ppe") + 1 and "lease_non_current" in keys
    rows = {r["key"]: r for r in an.comparison(then, now, "total_assets")}
    assert rows["rou"]["values"] == [0, 90] and rows["total_assets"]["shares"] == [100, 100]


# ---- through the application


def analysis(api, w, start="2025-01-01", end="2025-12-31", expect=200, **extra):
    return api("GET", f"{w.path}/analysis", expect, params={"start": start, "end": end} | extra)


def test_analysis_of_one_year(books):  # noqa: F811
    w = books
    r = analysis(w.exe, w)
    assert r["blocked"] and len(r["unmapped"]) == 22 and "ratios" not in r
    params = {"start": "2025-01-01", "end": "2025-12-31"}
    assert code(w.exe("GET", f"{w.path}/analysis/file", 409, params=params)) == "statements_blocked"
    confirm_lines(w, **CHOICES)
    r = analysis(w.exe, w)
    head = {h["key"]: h["values"] for h in r["headline"]}
    assert head["revenue"] == ["7129299.75", None] and head["net_profit"][0] == "577234.55"
    assert head["ebitda"][0] == "1006234.55"  # 577,234.55 + finance 84,000 + depreciation 345,000
    ratio = {m["key"]: m for m in r["ratios"]}
    assert ratio["interest_coverage"]["values"] == ["7.8718", None]  # 661,234.55 / 84,000
    assert "no_comparative" in [x["code"] for x in ratio["net_margin"]["limits"]] and ratio["net_margin"]["status"] == "neutral"
    assert not r["compared"] and r["bridge"] is None and r["movers"] == [] and r["trend"]["known"] == 0
    assert r["cash"]["cash_end"] == "1771266.25"

    for lang, name in (("ar", "النسب المالية"), ("en", "Financial ratios")):
        content = w.exe("GET", f"{w.path}/analysis/file", params=params | {"lang": lang}).content
        sheet = load_workbook(io.BytesIO(content))[name]
        assert any(c.value == pytest.approx(7.8718) for c in sheet["B"])
    assert any(e["action"] == "analysis.export" for e in w.aud("GET", f"{w.path}/audit-log"))
    assert code(analysis(w.outsider, w, expect=404)) == "not_found"
    assert code(analysis(w.exe, w, "2024-01-01", "2024-12-31", 404)) == "no_statement_data"


def test_partner_names_are_for_those_who_may_read_imports(books):  # noqa: F811
    w = books
    confirm_lines(w, **CHOICES)
    b = upload(w.acc, w.path, ledger([("مؤسسة أ", 2000000), ("مؤسسة ج", 600000), ("مؤسسة ب", -131570.60)], 2468429.40), "customer_balances")
    post(w, map_file(w.acc, w.path, b, period_id=w.december["id"]))
    [top] = analysis(w.aud, w)["partners"]
    assert (top["count"], top["total"]) == (2, "2600000.00") and top["top"][0] == {"name": "مؤسسة أ", "amount": "2000000.00", "share": "76.9231"}
    assert analysis(w.exe, w)["partners"] == []


def test_comparison_and_months_from_monthly_trial_balances(world):
    w = world
    this_year = {p["end_date"]: p for p in year(w, "2026-01-01")}
    last_year = {p["end_date"]: p for p in next(y for y in _years(w, "2025-01-01") if y["name"] == "2025")["periods"]}
    post_chart(w)
    for periods, day, sales in ((this_year, "2026-01-31", 100), (this_year, "2026-02-28", 250), (this_year, "2026-06-30", 900), (last_year, "2025-06-30", 600)):
        post(w, map_file(w.acc, w.path, upload(w.acc, w.path, simple_tb(sales)), period_id=periods[day]["id"], movement_scope="ytd"))
    confirm_lines(w, a1101="cash", a3201="retained_earnings", a4101="revenue_gross")
    r = analysis(w.exe, w, "2026-01-01", "2026-06-30")
    assert r["compared"] and r["compare_end"] == "2025-06-30" and r["months"] == 6
    assert [(h["values"], h["change_pct"]) for h in r["headline"] if h["key"] == "revenue"] == [(["900.00", "600.00"], "50.00")]
    assert [m["effect"] for m in r["movers"]] == ["300.00"] and r["bridge"]["steps"][0]["effect"] == "300.00"
    months = [m["values"] and m["values"]["revenue"] for m in r["trend"]["months"]]
    # March to June are known only together, so none of them is shown
    assert months == ["100.00", "150.00", *[None] * 10] and r["trend"]["known"] == 2
    roe = lambda **x: next(m for m in analysis(w.exe, w, "2026-01-01", "2026-06-30", **x)["ratios"] if m["key"] == "roe")["values"][0]
    assert roe() == "327.2727"  # 900 x 2 / average of 100 and 1,000
    assert roe(annualise=False) == "163.6364" and roe(annualise=False, average=False) == "90.00"
