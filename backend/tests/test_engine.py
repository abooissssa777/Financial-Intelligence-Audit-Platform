from decimal import Decimal as D

import pytest

from app.engine import chart
from app.engine.numbers import money, parse_amount
from app.engine.trial_balance import Context, SourceRow, check_mapping, validate

SIX = {"code", "name", "opening_debit", "opening_credit", "movement_debit", "movement_credit", "closing_debit", "closing_credit"}
TWO = {"code", "name", "closing_debit", "closing_credit"}


@pytest.mark.parametrize(
    "raw,value",
    [
        ("1,234,567.89", "1234567.89"), ("١٬٢٣٤٫٥٠", "1234.50"), ("(500.25)", "-500.25"), ("500-", "-500"),
        ("-0.01", "-0.01"), ("−7", "-7"), ("-", "0"), ("SAR 1,000", "1000"), ("1000 ر.س", "1000"), ("\u200f٢٥٠", "250"),
        (".5", "0.5"), ("0", "0"), ("( SAR 12 )", "-12"), ("99999999999999.99", "99999999999999.99"),
    ],
)  # fmt: skip
def test_amounts_read_exactly(raw, value):
    a = parse_amount(raw)
    assert (a.value, a.error, a.rounded) == (D(value), None, False)


@pytest.mark.parametrize("raw", ["1.234,56", "1,23", "12,34,567", "abc", "=A1+B1", "#REF!", "1 2", "(5", "--5", "1e5", "SAR", "()", "1000000000000000"])
def test_ambiguous_amounts_are_reported_not_guessed(raw):
    assert parse_amount(raw).error == "invalid_number"


def test_blank_is_not_zero_and_rounding_is_flagged():
    assert parse_amount("  ").value is None
    a = parse_amount("1.00005")
    assert a.rounded and a.value == D("1.0000")
    assert money(D(5)) == "5.00" and money(D("1.2345")) == "1.2345" and money(None) is None


def test_mapping_rules():
    assert check_mapping(TWO) is None and check_mapping(SIX) is None
    assert check_mapping(TWO - {"code"}) == "mapping_code_required"
    assert check_mapping(TWO - {"closing_credit"}) == "mapping_pair_incomplete"
    assert check_mapping(TWO | {"closing_balance"}) == "mapping_pair_and_balance"
    assert check_mapping({"code", "movement_debit", "movement_credit"}) == "mapping_closing_required"
    assert check_mapping({"code", "opening_balance", "movement_debit", "movement_credit"}) is None


def run(rows, mapped=TWO, **kw):
    source = []
    for n, r in enumerate(rows, 10):
        excluded = isinstance(r, tuple)
        code, name, *amounts = r
        fields = [f for f in ("opening_debit", "opening_credit", "opening_balance", "movement_debit", "movement_credit", "closing_debit", "closing_credit", "closing_balance") if f in mapped]
        source.append(SourceRow(n, {"code": code, "name": name, **dict(zip(fields, amounts, strict=True))}, list(r), excluded))
    kw.setdefault("create_missing", True)
    kw.setdefault("tolerance", D("0.01"))
    return validate(source, Context(mapped=set(mapped), **kw))


def codes(result, row=None):
    found = result.issues if row is None else result.row_issues.get(row, [])
    return {i["code"] for i in found}


def test_balanced():
    r = run([["1", "Cash", "100", ""], ["2", "Capital", "", "100"]], accounts={"1": "asset", "2": "equity"})
    assert r.error_count == 0 and not r.issues
    assert r.totals["closing"] == {"debit": "100.00", "credit": "100.00", "difference": "0.00"}
    assert "opening" not in r.totals  # absent, not reported as zero


def test_unbalanced_and_tolerance():
    r = run([["1", "a", "100.02", ""], ["2", "b", "", "100"]])
    assert r.error_count == 1 and r.issues[0]["params"]["difference"] == "0.02"
    r = run([["1", "a", "100.01", ""], ["2", "b", "", "100"]])
    assert r.error_count == 0 and codes(r) == {"within_tolerance"}


def test_exact_where_floats_drift():
    r = run([[str(i), "x", "0.1", ""] for i in range(10, 40)] + [["99", "y", "", "3"]], tolerance=D(0))
    assert not r.issues


def test_closing_derived_and_roll_forward():
    m = SIX - {"closing_debit", "closing_credit"}
    r = run([["1", "a", "10", "", "5", "20"], ["2", "b", "", "10", "20", "5"]], m)
    assert [ln.closing for ln in r.lines] == [(D(0), D(5)), (D(5), D(0))] and all(ln.closing_derived for ln in r.lines)
    r = run([["1", "a", "10", "", "5", "", "14", ""], ["2", "b", "", "10", "", "5", "", "14"]], SIX)
    assert codes(r, 10) >= {"roll_forward"} and r.error_count == 2


def test_signed_balance_is_debit_positive():
    r = run([["1", "a", "70"], ["2", "b", "(70)"]], {"code", "name", "closing_balance"})
    assert r.error_count == 0 and r.lines[1].closing == (D(0), D(70))


def test_summary_accounts_found_at_every_level_and_totals_exclude_them():
    rows = [["1", "Assets", "100", ""], ["11", "Current", "100", ""], ["1101", "Cash", "60", ""], ["1102", "Bank", "40", ""], ["2101", "AP", "", "100"]]
    r = run(rows)
    assert codes(r, 10) >= {"summary_account"} and codes(r, 11) >= {"summary_account"} and "summary_account" not in codes(r, 12)
    r = run([tuple(rows[0]), tuple(rows[1]), *rows[2:]])
    assert r.error_count == 0 and r.totals["closing"]["debit"] == "100.00"


def test_prefix_alone_does_not_make_a_summary():
    r = run([["1", "Cash", "30", ""], ["10", "Bank", "70", ""], ["2", "Cap", "", "100"]])
    assert "summary_account" not in codes(r, 10)


def test_total_row_must_be_excluded_then_acts_as_control():
    rows = [["1", "a", "100", ""], ["2", "b", "", "100"]]
    assert codes(run([*rows, ["", "الإجمالي", "100", "100"]]), 12) == {"total_row"}
    assert not codes(run([*rows, ("", "Total", "100", "100")]))
    assert codes(run([*rows, ("", "Total", "999", "999")])) == {"control_total"}


def test_an_account_named_total_with_a_code_is_an_account():
    r = run([["1", "Total Energies receivable", "1", ""], ["2", "b", "", "1"]])
    assert r.error_count == 0


def test_row_problems():
    r = run([["1", "a", "5", "3"], ["1", "b", "-2", ""], ["", "c", "7", ""], ["7", "", "x", ""]])
    assert codes(r, 10) >= {"both_sides", "duplicate_code"}
    assert codes(r, 11) >= {"negative_amount", "duplicate_code"}
    assert "missing_code" in codes(r, 12) and codes(r, 13) >= {"invalid_number", "missing_name"}


def test_unknown_accounts_and_unexpected_side():
    r = run([["1", "a", "", "5"], ["2", "b", "5", ""]], accounts={"1": "asset", "2": None}, create_missing=False)
    assert codes(r, 10) == {"unexpected_side"} and codes(r, 11) == set()
    r = run([["9", "z", "0", "0"]], create_missing=False)
    assert codes(r, 10) == {"unknown_account"}


def test_opening_compared_with_previous_closing():
    m = SIX - {"closing_debit", "closing_credit"}
    rows = [["1", "a", "10", "", "0", "0"], ["2", "b", "", "10", "0", "0"]]
    r = run(rows, m, previous_closing={"1": D(12), "2": D(-10), "3": D(-2)})
    assert "opening_mismatch" in codes(r, 10) and "opening_mismatch" not in codes(r, 11)
    assert codes(r) == {"account_disappeared"} and r.error_count == 0


def test_no_rows():
    assert codes(run([])) == {"no_rows"}


def test_chart_never_guesses_types_and_checks_parents():
    def go(rows, existing=None):
        f = ("code", "name_en", "type", "parent_code")
        return chart.validate([SourceRow(i, dict(zip(f, r, strict=True))) for i, r in enumerate(rows)], existing or {}, set(f))

    lines, issues, _ = go([["1", "Assets", "Assets", ""], ["11", "Misc", "Clearing", "1"], ["12", "X", "", "77"], ["13", "Y", "asset", "13"]])
    # the second account's own wording is unknown, but the file places it under Assets
    assert [ln.type for ln in lines] == ["asset", "asset", None, "asset"]
    assert {i["code"] for i in issues[1]} == {"section_missing", "class_from_parent"}
    assert {i["code"] for i in issues[2]} == {"type_missing", "parent_not_found"}
    assert {i["code"] for i in issues[3]} == {"parent_cycle"}
    old = {"1": {"name_ar": "أصول", "name_en": "Old", "type": "asset", "section": None, "is_contra": False, "parent_code": None}}
    _, issues, _ = go([["1", "New", "", ""]], old)
    assert issues[0][-1:] == [{"code": "account_changes", "severity": "warning", "field": None, "params": {"fields": ["name_en"]}}]
