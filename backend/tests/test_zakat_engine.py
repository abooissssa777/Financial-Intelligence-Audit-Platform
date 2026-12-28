"""The examples that the Zakat, Tax and Customs Authority works out in its guidelines for the 1445H regulation."""

from decimal import Decimal as D

import pytest

from app.engine.zakat import Item, calculate


def items(*, equity, long=0, current=0, fixed=0, kept=0, stock=0, spare=0):
    """`kept`: non-current assets that are not deducted. `spare`: current assets that are."""
    rows = [
        Item("capital", "equity", D(equity), "equity"), Item("loans_non_current", "non_current_liabilities", D(long), "long"),
        Item("trade_payables", "current_liabilities", D(current), "current"), Item("ppe", "non_current_assets", D(fixed), "deduct"),
        Item("investments", "non_current_assets", D(kept), "keep"),
    ]  # fmt: skip
    whole = Item("inventory", "current_assets", D(stock + spare), "deduct", D(spare)) if spare else Item("inventory", "current_assets", D(stock), "keep")
    return [*rows, whole]


@pytest.mark.parametrize(
    ("name", "books", "profit", "adjustment", "base", "maximum", "final", "limit"),
    [
        ("general 6", {"equity": 100_000, "long": 30_000, "fixed": 55_000, "stock": 75_000}, 0, 0, 75_000, 100_000, 75_000, None),
        ("general 7", {"equity": 200_000, "long": 50_000, "fixed": 30_000, "stock": 220_000}, 0, 10_000, 210_000, 210_000, 210_000, None),
        ("general 15", {"equity": 100_000, "long": 70_000, "fixed": 50_000, "stock": 120_000}, 50_000, 5_000, 105_000, 105_000, 105_000, None),
        ("general 16", {"equity": 20_000, "long": 30_000, "fixed": 40_000, "stock": 15_000, "current": 5_000}, 19_000, 1_000, 11_000, 21_000, 16_000, "minimum"),
        ("general 17", {"equity": 30_000, "long": 20_000, "fixed": 55_000}, -9_000, 2_000, -3_000, 32_000, 0, "none"),
        ("general 18", {"equity": 30_000, "long": 30_000, "fixed": 45_000, "stock": 15_000}, -9_000, 4_000, 19_000, 34_000, 19_000, None),
    ],
)  # fmt: skip
def test_the_base_and_its_limits(name, books, profit, adjustment, base, maximum, final, limit):
    r = calculate(items(**books), D(profit), D(adjustment), 354)
    assert (r.base, r.maximum, r.final, r.limit) == (base, maximum, final, limit), name


@pytest.mark.parametrize(
    ("books", "excluded"),
    [
        ({"fixed": 56_000, "kept": 14_000, "long": 60_000}, 12_000),
        ({"fixed": 6_000_000, "kept": 2_000_000, "long": 6_000_000}, 1_500_000),
        ({"fixed": 4_000_000, "kept": 1_000_000, "long": 6_000_000}, 1_000_000),  # 1,200,000 but for the asset's own value
        ({"fixed": 10_500_000, "kept": 3_500_000, "long": 16_000_000}, 3_500_000),
    ],
)
def test_liabilities_behind_assets_that_stay_in_the_base(books, excluded):
    assert calculate(items(equity=1, **books), D(0), D(0), 354).excluded == excluded


@pytest.mark.parametrize(
    ("spare", "stock", "current", "added"),
    [
        (10_000, 90_000, 20_000, 2_000), (4_000_000, 6_000_000, 8_000_000, 3_200_000),
        (1_000_000, 1_000_000, 3_000_000, 1_000_000), (1_000_000, 7_000_000, 5_000_000, 625_000),
    ],
)  # fmt: skip
def test_liabilities_behind_current_assets_that_are_deducted(spare, stock, current, added):
    assert calculate(items(equity=1, spare=spare, stock=stock, current=current), D(0), D(0), 354).current_added == added


def test_the_rate_follows_the_days_and_the_saudi_share():
    of = lambda days, share=100: calculate(items(equity=75_000, stock=75_000), D(0), D(0), days, D(share)).zakat
    assert (of(354), of(365), of(426), of(354, 60)) == (D("1875.00"), D("1933.26"), D("2256.36"), D("1125.00"))


def test_adjusted_profit_against_assets_left_in_the_base():
    # Prominent amendments, example 13: 600,000 of assets and 2,000,000 of adjustments against 4,000,000 of adjusted profit
    r = calculate(items(equity=2_000_000, fixed=2_400_000, stock=600_000, long=0, current=0), D(2_000_000), D(2_000_000), 354)
    assert (r.minimum, r.limit, r.final) == (D(2_600_000), "minimum", D(2_600_000))


def test_what_the_guidelines_do_not_settle_is_flagged():
    # Losses of earlier years leave less equity than this year's profit, so the two limits pull apart
    r = calculate(items(equity=100, stock=5_000, current=4_900), D(1_000), D(0), 354)
    assert (r.minimum, r.maximum, r.conflict, r.final) == (D(1_000), D(100), True, D(100))
    # Short-term debts above short-term assets finance the rest, up to what is deducted
    r = calculate(items(equity=100, fixed=300, stock=50, current=250), D(0), D(0), 354)
    assert (r.current_excess, r.liabilities, r.base) == (D(200), D(200), D(0))


def test_parts_and_partners():
    lent = [Item("capital", "equity", D(500), "equity"), Item("partners_current", "equity", D(-100), "keep"), Item("cash", "current_assets", D(400), "keep")]
    r = calculate(lent, D(0), D(0), 354)
    assert (r.equity, r.current_assets, r.base) == (500, 500, 500)
    assert calculate([lent[0], Item("partners_current", "equity", D(-100), "equity"), lent[2]], D(0), D(0), 354).base == 400
    owed = Item("due_to_related", "current_liabilities", D(300), "equity", D(200))
    r = calculate([owed], D(0), D(0), 354)
    assert (r.equity, r.current) == (200, 100)
