"""The zakat of a year, or of the part of it that has a trial balance: every amount from the books, every treatment from a user."""

from datetime import date
from decimal import Decimal

from .engine import statements as st
from .engine import zakat as z
from .engine.lines import FACE_TITLES, LINES
from .engine.numbers import money
from .reporting import Books
from .zakat_text import RULES, SOURCES, notes, steps

ZERO = Decimal(0)
_NET = {"receivables": "receivables_gross", "inventory": "inventory_cost", "supplier_advances": "supplier_advances_gross"}
_PROFIT = ("ربح الفترة", "Profit of the period")


def dates(books: Books) -> list[dict]:
    """Dates with a trial balance, newest first. Before the year's end the result is an estimate for the days so far."""
    out = []
    for y in books.years:
        for p in reversed(y.periods):
            if p.end_date in books.tbs:
                out.append({"start": y.start_date, "end": p.end_date, "year": y.name, "whole": p.end_date == y.end_date})
    return out


def _items(books: Books, s: st.Snapshot) -> list[dict]:
    """The rows of the financial position with the accounts and presentation entries behind each."""
    rows: dict[str, dict] = {}

    def add(key: str, block: str, title: tuple[str, str], amount: Decimal, **where) -> None:
        row = rows.setdefault(key, {"key": key, "block": block, "ar": title[0], "en": title[1], "amount": ZERO, "accounts": []})
        row["amount"] += amount
        row["accounts"].append(where | {"amount": amount})

    def place(line: str, value: Decimal, **where) -> None:
        x = LINES[line]
        if x.block == "profit_or_loss":
            return add("profit", "equity", _PROFIT, -value, **where)
        sign = 1 if x.block.endswith("assets") else -1
        key = x.face if x.block.endswith("assets") else line
        add(key, x.block, FACE_TITLES.get(key, (LINES[_NET.get(key, line)].ar, LINES[_NET.get(key, line)].en)), sign * value, **where)
        if line in z.ALLOWANCES:  # the asset above is net of it, and the regulation adds it back as a provision
            add(line, "allowance", (x.ar, x.en), -value, **where)

    tb = next((t for t in books.tbs.values() if t.closing is s.accounts), None)
    for a, value in s.accounts.items():
        if value:
            x = books.accounts[a]
            place(books.mapping[a], value, code=x.code, name_ar=x.name_ar, name_en=x.name_en, batch_id=str(tb.batch_id) if tb else None, source_row_id=tb.rows.get(a) if tb else None)
    for e in s.reclasses:
        moved = {"code": None, "name_ar": "تسوية عرض", "name_en": "Presentation entry", "batch_id": None, "source_row_id": None}
        place(e.from_line, -e.amount, **moved)
        place(e.to_line, e.amount, **moved)
    order = {k: n for n, k in enumerate(z.RULES)}
    return sorted((r for r in rows.values() if r["amount"]), key=lambda r: order[r["key"]])


def _shares(partners) -> tuple[Decimal | None, Decimal]:
    """(the Saudi share or None when it is not settled, all shares together)."""
    if partners == "saudi":
        return Decimal(100), Decimal(100)
    listed = [(Decimal(p["share"]), p["saudi"]) for p in partners or []]
    total = sum((x for x, _ in listed), ZERO)
    return (sum((x for x, saudi in listed if saudi), ZERO) if total == 100 else None), total


def build(books: Books, end: date, inputs: dict) -> dict | None:
    """The whole calculation for the page and the report, or None without a trial balance at `end`.

    `inputs` is what users decided. Nothing is calculated while a decision is missing, or was made about another amount.
    """
    if end not in books.tbs:
        return None
    start = books.tbs[end].year_start
    year = next(y for y in books.years if y.start_date == start)
    head = {"start": start, "end": end, "whole": end == year.end_date, "days": (end - start).days + 1, "currency": books.company.base_currency}
    p = books.period(start, end)
    if open_ := st.unmapped([p.end], {}, books.mapping):
        return head | {"blocked": len(open_), "final": False}

    saved, items = inputs.get("items", {}), []
    for r in _items(books, p.end):
        rule, was = z.rule(r["key"], r["amount"]), saved.get(r["key"])
        fits = was and was["treatment"] in rule.options
        same = bool(fits) and was["amount"] == money(r["amount"])
        items.append(r | {
            "amount": money(r["amount"]), "options": rule.options, "proposed": rule.proposed, "article": rule.article,
            "treatment": was["treatment"] if fits else rule.proposed, "part": was.get("part") if same else None, "note": was.get("note") if fits else None,
            "confirmed": same, "changed": bool(was) and not same, "nature": z.NATURE[r["block"]],
            "accounts": [a | {"amount": money(a["amount"])} for a in sorted(r["accounts"], key=lambda a: (a["code"] is None, a["code"]))],
        })  # fmt: skip
    profit = st.figures(p.end, books.mapping).profit_ytd
    adjustments = inputs.get("adjustments", [])
    total = sum((Decimal(a["amount"]) * (1 if a["effect"] == "add" else -1) for a in adjustments), ZERO)
    partners = inputs.get("partners")
    share, shares = _shares(partners)
    open_points = {
        "items": sum(not i["confirmed"] for i in items), "adjustments": not adjustments and not inputs.get("no_adjustments"), "partners": share is None,
    }  # fmt: skip
    ready = not any(open_points.values())
    result = None
    if ready:
        found = z.calculate(
            [z.Item(i["key"], i["block"], Decimal(i["amount"]), i["treatment"], i["part"] and Decimal(i["part"])) for i in items],
            profit, total, head["days"], share,
        )  # fmt: skip
        result = _out(found)
    zakat_line = lambda line: -sum((v for a, v in p.end.accounts.items() if books.mapping.get(a) == line), ZERO)
    out = head | {
        "blocked": 0, "final": ready, "open": open_points, "items": items, "profit": money(profit), "adjustments": adjustments,
        "no_adjustments": bool(inputs.get("no_adjustments")), "adjustments_total": money(total), "partners": partners, "shares": str(shares),
        "saudi_share": None if share is None else str(share), "result": result,
        "recorded": {"payable": money(zakat_line("zakat_payable")), "expense": money(-zakat_line("zakat"))},
        "dividends": money(sum((e.amount for e in p.entries if e.kind == "dividends"), ZERO)),
        "expenses": [
            {"code": books.accounts[a].code, "name_ar": books.accounts[a].name_ar, "name_en": books.accounts[a].name_en, "amount": money(v)}
            for a, v in sorted(p.end.accounts.items(), key=lambda x: books.accounts[x[0]].code)
            if v and LINES[books.mapping[a]].block == "profit_or_loss"
        ],
    }  # fmt: skip
    pairs = lambda texts: [{"ar": a, "en": e} for a, e in texts]
    told = {"steps": steps(out), "notes": pairs(notes(out))} if ready else {"steps": [], "notes": []}
    return out | told | {"rules": pairs(RULES), "sources": [{"ar": t[0], "en": t[1], "url": url} for t, url in SOURCES]}


def _out(r: z.Result) -> dict:
    fields = (
        "equity", "long", "current", "non_current_assets", "current_assets", "deducted_non_current", "deducted_current", "deducted", "undeducted",
        "book_profit", "adjustments", "adjusted_profit", "excluded", "current_added", "current_excess", "liabilities", "base", "minimum", "maximum",
        "final", "saudi_base", "zakat",
    )  # fmt: skip
    parts = {k: {t: money(v) for t, v in p.items()} for k, p in r.parts.items()}
    return {f: money(getattr(r, f)) for f in fields} | {"limit": r.limit, "conflict": r.conflict, "parts": parts}
