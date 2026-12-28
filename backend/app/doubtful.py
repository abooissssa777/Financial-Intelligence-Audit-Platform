"""The allowance for doubtful debts at a date: the ageing from the books, the rates from a user or from past ageings."""

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .doubtful_file import explained
from .engine import doubtful as dd
from .engine.ageing import CONTROL_LINE
from .engine.numbers import money
from .models import Calculation
from .reporting import Ageing, Books

ZERO = Decimal(0)


def dates(books: Books) -> list[dict]:
    return [{"end": d, "has_tb": d in books.tbs} for d in sorted(books.ageing, reverse=True)]


def _days(bands: list[dict]) -> list[tuple]:
    return [(b["first"], b["last"]) for b in bands]


def key(band: dict) -> str:
    """What a rate is kept by, so it follows its band into the next ageing with the same bands."""
    return "not_due" if band["first"] is None else f"{band['first']}-{band['last'] or ''}"


def _past(books: Books, now: Ageing, end: date) -> list[tuple[date, Ageing]]:
    """The ageings up to `end` that have the same bands."""
    return [(d, a) for d, a in sorted(books.ageing.items()) if d <= end and _days(a.bands) == _days(now.bands)]


def build(books: Books, end: date, inputs: dict) -> dict | None:
    """The whole calculation, or None without an ageing at `end`. The allowance waits until nothing is missing."""
    if (ageing := books.ageing.get(end)) is None:
        return None
    bands, method = ageing.bands, inputs.get("method")
    lines = [(name, amounts) for name, _, amounts, _ in ageing.lines]
    balances: dict[str, Decimal] = {}
    for name, balance, _, _ in ageing.lines:
        balances[name] = balances.get(name, ZERO) + balance
    chosen = {s["name"]: s for s in inputs.get("specific", [])}
    e = dd.exposure(lines, len(bands), set(chosen))
    issues = []
    say = lambda code, severity="warning", **params: issues.append({"code": code, "severity": severity, "params": params})

    total = sum(balances.values(), ZERO)
    control = recorded = None
    if tb := books.tbs.get(end):
        if any(v and a not in books.mapping for a, v in tb.closing.items()):
            say("dd_unmapped")
        else:
            of = lambda line: sum((v for a, v in tb.closing.items() if books.mapping.get(a) == line), ZERO)
            control, recorded = of(CONTROL_LINE), -of("receivables_allowance")
            if abs(total - control) > books.company.balance_tolerance:
                say("dd_gap", total=money(total), control=money(control), difference=money(total - control))
    else:
        say("dd_no_tb")
    for name in chosen:
        if name not in e.specific:
            say("dd_specific_gone", name=name)

    history = None
    rates: list[Decimal | None] = [None] * len(bands)
    if method == "experience":
        typed = inputs.get("rates", {})
        rates = [Decimal(typed[key(b)]) if typed.get(key(b)) is not None else None for b in bands]
    elif method == "history":
        after, forward = inputs.get("after_default"), inputs.get("forward")
        past = _past(books, ageing, end)
        pairs = dd.months([dd.Table.of(d, [(n, x) for n, _, x, _ in a.lines]) for d, a in past])
        steps = dd.rolls(pairs, len(bands))
        if not dd.monthly(bands):
            say("dd_not_monthly", "error")
        elif not pairs:
            say("dd_no_history", "error")
        else:
            if after is not None and forward is not None:
                rates = dd.loss_rates(steps, Decimal(after), Decimal(forward))
            if len(pairs) < 12:
                say("dd_short_history", "info", months=len(pairs))
        history = {
            "tables": [d for d, _ in past],
            "months": [
                {"from": a.day, "to": b.day, "steps": [{"owed": money(x.owed), "moved": money(x.moved)} for x in dd.rolls([(a, b)], len(bands))]}
                for a, b in pairs
            ],
            "steps": [{"owed": money(s.owed), "moved": money(s.moved), "rate": None if s.rate is None else str(s.rate)} for s in steps],
            "missing": [i for i, s in enumerate(steps) if not s.owed],
        }  # fmt: skip
    rows = [
        {
            **b, "key": key(b), "amount": money(owed), "rate": None if rate is None else format(rate.normalize(), "f"),
            "allowance": None if rate is None else money(dd.allowance(owed, rate)),
        }
        for b, owed, rate in zip(bands, e.bands, rates, strict=True)
    ]  # fmt: skip
    specific = [
        {
            "name": n, "balance": money(e.specific[n]), "rate": s["rate"], "note": s["note"],
            "allowance": money(dd.allowance(e.specific[n], Decimal(s["rate"]))),
        }
        for n, s in chosen.items() if n in e.specific
    ]  # fmt: skip
    open_ = [r["key"] for r in rows if r["rate"] is None and Decimal(r["amount"])]
    ready = method is not None and not open_ and not any(i["severity"] != "info" for i in issues)
    needed = sum((Decimal(r["allowance"] or 0) for r in [*rows, *specific]), ZERO)
    result = None
    if ready:
        result = {"needed": money(needed), "recorded": money(recorded), "difference": money(needed - recorded)}
    return {
        "end": end, "currency": books.company.base_currency, "final": ready, "issues": issues, "method": method, "bands": rows, "specific": specific,
        "open": open_, "after_default": inputs.get("after_default"), "forward": inputs.get("forward"), "history": history,
        "customers": [
            {"name": n, "balance": money(b), "amounts": [money(x) for x in a], "batch_id": str(ageing.batch_id), "source_row_id": r}
            for n, b, a, r in sorted(ageing.lines, key=lambda x: -x[1])
        ],
        "total": money(total), "credits": money(e.credits), "owed": money(e.total), "control": money(control), "recorded": money(recorded), "result": result,
        "source": inputs.get("source"), "rules": [{"ar": a, "en": e} for a, e in explained(method)] if method else [],
    }  # fmt: skip


def for_statements(db: Session, books: Books, end: date, other_day: date) -> tuple[dict, dict | None] | None:
    """The ageing note of the statements: at their date and the comparative one, once each agrees with the trial balance."""

    def at(day: date) -> dict | None:
        inputs = db.scalar(
            select(Calculation.inputs).where(Calculation.company_id == books.company.id, Calculation.kind == "doubtful_debts", Calculation.as_of == day)
        )
        found = build(books, day, inputs or {})
        return found if found and found["control"] is not None and not any(i["code"] == "dd_gap" for i in found["issues"]) else None

    if (now := at(end)) is None:
        return None
    before = at(other_day)
    same = before and [b["key"] for b in before["bands"]] == [b["key"] for b in now["bands"]]
    return now, before if same else None
