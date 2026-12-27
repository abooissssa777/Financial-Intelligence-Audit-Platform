"""Prepares the posted balances for the analysis engine, for the analysis page, the dashboard and the Excel file."""

from datetime import date
from decimal import Decimal

from .engine import analysis as an
from .engine import partners
from .engine import statements as st
from .engine.lines import LINES
from .engine.numbers import money
from .models import FiscalYear
from .reporting import DAY, ZERO, Books, _year_back, build, st_flow

TREND = ("revenue", "gross_profit", "operating_profit", "net_profit")
TOP = 5
MOVERS = 10


def _months(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + end.month - start.month + 1


def build_analysis(books: Books, start: date, end: date, method: an.Method, see_partners: bool) -> dict | None:
    """Ratios, comparisons and dashboard figures for one period against the same period last year."""
    report = build(books, start, end, "last_year")
    if report is None:
        return None
    head = {k: report[k] for k in ("start", "end", "year_start", "currency", "final", "blocked", "issues")}
    head |= {"compare_start": _year_back(start - DAY) + DAY, "compare_end": _year_back(end), "average": method.average, "annualise": method.annualise}
    if report["blocked"]:
        return head | {"unmapped": report["unmapped"]}

    m = books.mapping
    p, before = books.period(start, end), books.period(head["compare_start"], head["compare_end"])
    months = _months(start, end)
    column = lambda x, a, b: x and an.column(x, m, (b - a).days + 1, months, method)
    now, earlier = column(p, start, end), column(before, head["compare_start"], head["compare_end"])
    split = lambda x: {e.kind for e in x.end.reclasses if e.kind in partners.OPPOSITE}
    tables = {
        "profit": an.comparison(st.profit_or_loss(p, m) or [], before and st.profit_or_loss(before, m), "revenue"),
        "position": an.comparison(st.position(p.end, m), before and st.position(before.end, m), "total_assets"),
    }
    cash = {r["key"]: r["value"] for r in st.cash_flows(p, m) or []}
    return head | _texts({
        "compared": before is not None,
        "months": months,
        "groups": [{"key": k, "ar": ar, "en": en} for k, (ar, en) in an.GROUPS.items()],
        "headline": an.headline(now, earlier),
        "ratios": an.ratios(now, earlier, method, bool(before) and split(p) != split(before)),
        "tables": tables,
        "bridge": an.bridge(p, before, m),
        "movers": _movers(books, p, before),
        "cash": {k: cash[k] for k in ("cash_start", "net_operating", "net_investing", "net_financing", "cash_end")} if cash else None,
        "partners": _top_partners(books, p, end) if see_partners else [],
        "trend": _trend(books, end),
    })  # fmt: skip


def _texts(x):
    """Amounts leave as decimal strings, like everywhere else in the API."""
    if isinstance(x, Decimal):
        return money(x)
    if isinstance(x, dict):
        return {k: _texts(v) for k, v in x.items()}
    return [_texts(v) for v in x] if isinstance(x, list) else x


def _movers(books: Books, p: st.Period, before: st.Period | None) -> list[dict]:
    """The income and expense accounts that changed profit most against the same period last year."""
    if before is None:
        return []
    found = []
    for a, line in books.mapping.items():
        if LINES[line].block != "profit_or_loss":
            continue
        now, then = st_flow(p, a), st_flow(before, a)
        if now is None or then is None or now == then:
            continue
        x = books.accounts[a]
        found.append({"id": a, "code": x.code, "name_ar": x.name_ar, "name_en": x.name_en, "line": line, "values": [-now, -then], "effect": then - now})
    return sorted(found, key=lambda x: (-abs(x["effect"]), x["code"]))[:MOVERS]


def _top_partners(books: Books, p: st.Period, end: date) -> list[dict]:
    """The largest customers and suppliers, from lists that agree with the trial balance."""
    out = []
    for kind in partners.CONTROL_LINE:
        detail = books.partners.get((kind, end))
        if not detail or books.partner_difference(kind, end, p.end.accounts):
            continue
        sign = 1 if kind == "customer_balances" else -1
        owed = sorted(((sign * b, n) for n, b, _ in detail.lines if sign * b > 0), key=lambda x: (-x[0], x[1]))
        total = sum((b for b, _ in owed), ZERO)
        if total:
            top = [{"name": n, "amount": b, "share": b / total * 100} for b, n in owed[:TOP]]
            out.append({"kind": kind, "count": len(owed), "total": total, "top": top, "top_share": sum((x["share"] for x in top), ZERO)})
    return out


def _trend(books: Books, end: date) -> dict:
    """Month by month over the fiscal year of `end` and the one before. A month without its own figures stays empty."""
    year = next(y for y in books.years if y.start_date <= end <= y.end_date)
    last = next((y for y in books.years if y.end_date == year.start_date - DAY), None)
    earlier = _monthly(books, last) if last else [None] * 12
    months = [
        {"number": x.number, "end": x.end_date, "values": v, "earlier": e}
        for x, v, e in zip(year.periods, _monthly(books, year), earlier, strict=True)
    ]
    return {"year": year.name, "earlier_year": last and last.name, "months": months, "known": sum(x["values"] is not None for x in months)}


def _monthly(books: Books, year: FiscalYear) -> list[dict | None]:
    out = []
    for x in year.periods:
        p = books.period(x.start_date, x.end_date)
        ready = p and not st.unmapped([s for s in (p.end, p.start) if s], None, books.mapping)
        rows = st.profit_or_loss(p, books.mapping) if ready else None
        out.append(rows and {r["key"]: r["value"] for r in rows if r["key"] in TREND})
    return out
