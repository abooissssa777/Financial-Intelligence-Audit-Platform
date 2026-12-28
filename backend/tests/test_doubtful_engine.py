"""The provision matrix, worked out by hand beside each test. Every figure is fictional."""

from datetime import date
from decimal import Decimal as D

import pytest

from app.engine import ageing, doubtful
from app.engine.trial_balance import SourceRow

ds = lambda *x: [D(v) for v in x]
BANDS = [
    {"label": "Not due", "first": None, "last": None}, {"label": "1-30", "first": 1, "last": 30},
    {"label": "31-60", "first": 31, "last": 60}, {"label": "Older", "first": 61, "last": None},
]  # fmt: skip


def test_credits_settle_the_oldest_first():
    assert doubtful.settled(ds(100, 50, -70, 40)) == ds(100, 20, 0, 0)
    e = doubtful.exposure([("a", ds(100, 50, -70, 40)), ("b", ds(0, 0, 0, -30)), ("c", ds(0, 0, 0, 500))], 4, {"c"})
    assert (e.bands, e.credits, e.specific, e.total) == (ds(100, 20, 0, 0), 30, {"c": 500}, 620)


def test_rates_from_past_ageings():
    t = lambda m, **c: doubtful.Table.of(date(2025, m, 28), [(k, ds(*v)) for k, v in c.items()])
    tables = [
        t(1, a=(1000, 200, 100, 0), b=(500, 0, 0, 80)),
        t(2, a=(900, 400, 50, 60), b=(500, 100, 0, 70)),  # a: 400 of 1,000, 50 of 200, 60 of 100. b: 100 of 500
        t(3, a=(900, 300, 100, 90)),  # a: 300 of 900, 100 of 400, 50 of 50. b paid everything
        t(6, a=(1, 1, 1, 1)),  # no month before it
    ]
    pairs = doubtful.months(tables)
    assert [(a.day.month, b.day.month) for a, b in pairs] == [(1, 2), (2, 3)]
    steps = doubtful.rolls(pairs, 4)
    assert [(s.owed, s.moved) for s in steps] == [(2900, 800), (700, 150), (150, 110)]
    # 80% lost after default: 80 x 110/150 = 58.6667, x 150/700 = 12.5714, x 800/2900 = 3.4680
    assert doubtful.loss_rates(steps, D(80), D(0)) == ds("3.4680", "12.5714", "58.6667", "80.0000")
    assert doubtful.loss_rates(steps, D(80), D(50))[-2:] == ds("88.0000", "100.0000")
    nothing = doubtful.rolls([], 4)
    assert doubtful.loss_rates(nothing, D(80), D(0)) == [None, None, None, D(80)]
    assert doubtful.monthly(BANDS) and not doubtful.monthly([{"first": 1, "last": 90}, {"first": 91, "last": None}])
    assert doubtful.allowance(D("1234.56"), D("3.468")) == D("42.81")


@pytest.mark.parametrize(
    ("titles", "days"),
    [
        (["", "At Date", "1-30", "31-60", "61-90", "91-120", "Older", "Total"], [(1, 30), (31, 60), (61, 90), (91, 120), (121, None)]),
        (["العميل", "غير مستحق", "من 1 إلى 30 يوم", "من ٣١ الى ٦٠", "أكثر من 60 يوم", "الإجمالي"], [(1, 30), (31, 60), (61, None)]),
        (["Customer", "0-30", "30-60", "60-90", "90+", "Balance"], [(1, 30), (31, 60), (61, 90), (91, None)]),
        (["Name", "1 - 30 days", "31 - 60 days", "> 60 days", ""], [(1, 30), (31, 60), (61, None)]),
        (["Name", "1-30", "61-90", "Older"], None),  # a gap
        (["Name", "31-60", "Older"], None),  # nothing says where the first month is
        (["Name", "Older", ">60"], None),
    ],
)
def test_bands_are_read_from_the_titles(titles, days):
    fields, bands = {}, iter(ageing.BANDS)
    for i, x in enumerate(titles):
        what = ageing.read_title(x)
        if what:
            fields[what if isinstance(what, str) else next(bands)] = i
    found = ageing.bands_of(fields, titles)
    assert (found and [(b["first"], b["last"]) for b in found if b["field"] != "not_due"]) == days
    if found and "not_due" in fields:
        assert found[0]["field"] == "not_due"


@pytest.mark.parametrize("title", ["Invoice Date", "31/12/2025", "2025", "Account", "Period 1", "", "Currency"])
def test_other_titles_are_not_bands(title):
    assert ageing.read_title(title) is None


def test_validation_of_an_ageing():
    bands = [{"field": "not_due"}, {"field": "band1"}]
    rows = [
        SourceRow(1, {"partner": "عميل أ", "not_due": "100", "band1": "50", "total": "150"}),
        SourceRow(2, {"partner": "عميل ب", "not_due": "(20)", "band1": "", "total": "-20"}),
        SourceRow(3, {"partner": "عميل ج", "not_due": "10", "band1": "5", "total": "20"}),
        SourceRow(4, {"partner": "", "not_due": "", "band1": "", "total": ""}),
        SourceRow(5, {"partner": "الإجمالي", "not_due": "90", "band1": "55", "total": "150"}),
    ]
    lines, issues, batch, totals = ageing.validate(rows, {"partner", "not_due", "band1", "total"}, bands, D("0.01"), D(145))
    assert [(x.name, x.amounts) for x in lines] == [("عميل أ", ds(100, 50)), ("عميل ب", ds(-20, 0)), ("عميل ج", ds(10, 5))]
    assert [i["code"] for i in issues[3]] == ["ageing_row_total"] and [i["code"] for i in batch] == ["partner_match"]
    assert totals["closing"]["difference"] == "145.00"
    assert ageing.check_mapping({"partner", "total"}) == "mapping_bands_required"
