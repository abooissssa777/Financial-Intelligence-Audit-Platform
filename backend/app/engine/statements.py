"""Deterministic financial statements from account balances.

Pure functions: no database, no network, no AI. Every balance here is debit-positive; signs change only on presentation.
A figure that the source cannot support is None and is named in `issues`. It is never estimated.
"""

from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass, field, replace
from decimal import Decimal

from .lines import LINES, POSITION_BLOCKS, face_title

ZERO = Decimal(0)
Keep = Collection[str]
NONE: Keep = ()
TITLES = {
    "non_current_assets": ("الأصول غير المتداولة", "Non-current assets"),
    "current_assets": ("الأصول المتداولة", "Current assets"),
    "equity": ("حقوق الملكية", "Equity"),
    "non_current_liabilities": ("الالتزامات غير المتداولة", "Non-current liabilities"),
    "current_liabilities": ("الالتزامات المتداولة", "Current liabilities"),
}
TOTALS = {
    "non_current_assets": ("إجمالي الأصول غير المتداولة", "Total non-current assets"),
    "current_assets": ("إجمالي الأصول المتداولة", "Total current assets"),
    "equity": ("إجمالي حقوق الملكية", "Total equity"),
    "non_current_liabilities": ("إجمالي الالتزامات غير المتداولة", "Total non-current liabilities"),
    "current_liabilities": ("إجمالي الالتزامات المتداولة", "Total current liabilities"),
}
# What a person can say about a movement recorded directly in retained earnings, with its effect on them
EQUITY_KINDS = ("dividends", "prior_year", "capitalised")
# What a trial balance cannot say about cash, and a person has to: balances at a date, and amounts of a period
OWED_KINDS = ("asset_payables", "asset_receivables", "interest_payables")
FLOW_KINDS = ("asset_financed", "loans_received")
# A transaction between two lines that no cash passed through, such as a company merged against its investment
NON_CASH = "non_cash"
# The part of a liability due within a year of a date: kind -> (non-current line, current line)
DUE_KINDS = {"lease_due": ("lease_non_current", "lease_current"), "loans_due": ("loans_non_current", "loans_current")}


@dataclass(frozen=True)
class Entry:
    """A documented decision by a user. It changes presentation only, never a posted balance."""

    id: str
    kind: str  # "reclass", "customers", "suppliers" (from the partner balances) or one of the kinds above
    # reclass: moved from one line to another. Equity kinds: positive reduces retained earnings.
    # OWED_KINDS: the change over the period, as one entry for its end and a negative one for its start
    # NON_CASH: one entry for each of the two lines, debit-positive
    amount: Decimal
    from_line: str | None = None  # OWED_KINDS: the line whose balance includes the amount
    to_line: str | None = None


@dataclass
class Snapshot:
    """Balances at one date. `profit` is the year-to-date profit still sitting in the income and expense accounts."""

    accounts: dict[str, Decimal]  # account id -> net, debit-positive
    reclasses: list[Entry] = field(default_factory=list)
    closes_year: bool = False  # the income and expense balances here belong to a finished year


@dataclass
class Period:
    """What is needed for one column."""

    end: Snapshot
    start: Snapshot | None = None  # the day before the period starts
    start_is_year_start: bool = True
    movements: dict[str, tuple[Decimal, Decimal]] | None = None  # account id -> (debit, credit) within the period
    entries: list[Entry] = field(default_factory=list)  # equity kinds dated within the period, and answers about cash


@dataclass
class Figures:
    position: dict[str, Decimal]  # line -> net, debit-positive, after reclassification
    profit_ytd: Decimal  # credit-positive


@dataclass(frozen=True)
class Part:
    """One term of a figure. A row that carries parts is their sum, so its details always add up to it."""

    source: str  # "end" and "start" balance, "debit" and "credit" movement, "result" of the period, "entry", "figure"
    key: str  # a line; for "entry" its kind; for "figure" the key of a row on another statement
    sign: int = 1
    line: str | None = None  # only the entries about this line


def row(key: str, title: tuple[str, str], value, kind: str = "line", lines=(), entries=(), parts=()) -> dict:
    return {
        "key": key, "ar": title[0], "en": title[1], "value": value, "kind": kind, "lines": list(lines), "entries": list(entries),
        "parts": list(parts),
    }  # fmt: skip


def change(*lines: str) -> list[Part]:
    """What the balances of `lines` did to cash: an asset that grew used it, a liability that grew provided it."""
    return [Part(source, x, sign) for x in lines for source, sign in (("end", -1), ("start", 1))]


def result(*lines: str, sign: int = 1) -> list[Part]:
    return [Part("result", x, sign) for x in lines]


def comparable(a: Snapshot, b: Snapshot) -> tuple[Snapshot, Snapshot]:
    """Drop a split of customers or suppliers that only one of the two dates has: it would look like a cash movement."""
    both = {e.kind for e in a.reclasses} & {e.kind for e in b.reclasses} | {"reclass"}
    return tuple(replace(s, reclasses=[e for e in s.reclasses if e.kind in both]) for s in (a, b))


def by_line(accounts: dict[str, Decimal], mapping: dict[str, str]) -> dict[str, Decimal]:
    out: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for account, amount in accounts.items():
        if amount:
            out[mapping[account]] += amount
    return out


def unmapped(snapshots: list[Snapshot], movements, mapping: dict[str, str]) -> set[str]:
    """Accounts that carry an amount somewhere but have no confirmed line."""
    found = {a for s in snapshots for a, v in s.accounts.items() if v and a not in mapping}
    return found | {a for a, (d, c) in (movements or {}).items() if (d or c) and a not in mapping}


def figures(s: Snapshot, mapping: dict[str, str]) -> Figures:
    lines = by_line(s.accounts, mapping)
    position = defaultdict(lambda: ZERO, {k: v for k, v in lines.items() if LINES[k].block in POSITION_BLOCKS})
    profit = -sum((v for k, v in lines.items() if LINES[k].block not in POSITION_BLOCKS), ZERO)
    if s.closes_year:
        position["retained_earnings"] -= profit
        profit = ZERO
    for e in s.reclasses:
        position[e.from_line] -= e.amount
        position[e.to_line] += e.amount
    return Figures(position, profit)


def reclass(e_id: str, from_line: str, to_line: str, amount: Decimal) -> Entry:
    """Move a presented amount from one row to another. `amount` is positive as shown on the `from` row."""
    sign = 1 if LINES[from_line].block.endswith("assets") else -1
    return Entry(e_id, "reclass", amount * sign, from_line, to_line)


def due_within_year(s: Snapshot, mapping: dict[str, str], e_id: str, kind: str, amount: Decimal) -> Entry | None:
    """The move that makes the current line show `amount`. None when the whole liability is smaller than that."""
    non_current, current = DUE_KINDS[kind]
    now = figures(s, mapping).position
    held, shown = -now.get(non_current, ZERO), -now.get(current, ZERO)
    if amount > held + shown:
        return None
    return Entry(e_id, "reclass", shown - amount, non_current, current)


def position(s: Snapshot, mapping: dict[str, str], keep: Keep = NONE) -> list[dict]:
    """Statement of financial position. `keep`, here and below: lines whose rows are shown even when they come to nothing."""
    f = figures(s, mapping)
    rows, totals = [], {}
    for block in POSITION_BLOCKS:
        sign = 1 if block.endswith("assets") else -1
        rows.append(row(block, TITLES[block], None, "heading"))
        total = ZERO
        for face in dict.fromkeys(x.face for x in LINES.values() if x.block == block):
            members = [x.code for x in LINES.values() if x.face == face and x.block == block]
            value = sign * sum((f.position.get(m, ZERO) for m in members), ZERO)
            total += value
            entries = [e.id for e in s.reclasses if e.from_line in members or e.to_line in members]
            if value or entries or any(f.position.get(m) or m in keep for m in members):
                rows.append(row(face, face_title(face), value, lines=members, entries=entries, parts=[Part("end", m, sign) for m in members]))
        if block == "equity":
            total += f.profit_ytd
            if f.profit_ytd:
                rows.append(row("profit_ytd", ("ربح (خسارة) السنة حتى تاريخه", "Profit (loss) for the year to date"), f.profit_ytd, parts=[Part("figure", "profit_ytd")]))
        totals[block] = total
        rows.append(row(f"total_{block}", TOTALS[block], total, "subtotal"))
        if block == "current_assets":
            rows.append(row("total_assets", ("إجمالي الأصول", "Total assets"), totals["non_current_assets"] + total, "total"))
    liabilities = totals["non_current_liabilities"] + totals["current_liabilities"]
    rows.append(row("total_liabilities", ("إجمالي الالتزامات", "Total liabilities"), liabilities, "subtotal"))
    rows.append(row("total_equity_liabilities", ("إجمالي حقوق الملكية والالتزامات", "Total equity and liabilities"), totals["equity"] + liabilities, "total"))
    return rows


def results(p: Period, mapping: dict[str, str]) -> dict[str, Decimal] | None:
    """Income and expenses of the period by line, credit-positive. None when the start is not known."""
    end = by_line(p.end.accounts, mapping)
    start: dict[str, Decimal] = {}
    if not p.start_is_year_start:
        if p.start is None:
            return None
        start = by_line(p.start.accounts, mapping)
    return defaultdict(
        lambda: ZERO,
        {k: start.get(k, ZERO) - end.get(k, ZERO) for k, x in LINES.items() if x.block == "profit_or_loss"},
    )


def _sum(values: dict[str, Decimal], *faces: str) -> Decimal:
    return sum((v for k, v in values.items() if LINES[k].face in faces), ZERO)


OPERATING = ("revenue", "cost_of_sales", "biological_gain", "selling", "admin", "credit_losses", "other_income", "other_expenses")
BEFORE_ZAKAT = (*OPERATING, "finance_income", "finance_cost", "associates_share")


def profit_or_loss(p: Period, mapping: dict[str, str], keep: Keep = NONE) -> list[dict] | None:
    r = results(p, mapping)
    if r is None:
        return None
    rows = []

    def add(*faces: str) -> None:
        for face in faces:
            members = [x.code for x in LINES.values() if x.face == face]
            if any(r.get(m) or m in keep for m in members) or face in ("revenue", "cost_of_sales"):
                rows.append(row(face, face_title(face), _sum(r, face), lines=members, parts=result(*members)))

    add("revenue", "cost_of_sales")
    rows.append(row("gross_profit", ("إجمالي الربح", "Gross profit"), _sum(r, "revenue", "cost_of_sales"), "subtotal"))
    add("biological_gain", "selling", "admin", "credit_losses", "other_income", "other_expenses")
    rows.append(row("operating_profit", ("الربح من العمليات", "Operating profit"), _sum(r, *OPERATING), "subtotal"))
    add("finance_income", "finance_cost", "associates_share")
    rows.append(row("profit_before_zakat", ("الربح قبل الزكاة", "Profit before zakat"), _sum(r, *BEFORE_ZAKAT), "subtotal"))
    add("zakat")
    rows.append(row("net_profit", ("صافي ربح (خسارة) الفترة", "Net profit (loss) for the period"), sum(r.values(), ZERO), "total"))
    return rows


def _change(p: Period, mapping: dict[str, str]) -> dict[str, Decimal]:
    end, start = (figures(s, mapping).position for s in comparable(p.end, p.start))
    return defaultdict(lambda: ZERO, {k: end.get(k, ZERO) - start.get(k, ZERO) for k in {*end, *start}})


def comprehensive_income(p: Period, mapping: dict[str, str], keep: Keep = NONE) -> list[dict] | None:
    r = results(p, mapping)
    if r is None or p.start is None:
        return None
    net, other = sum(r.values(), ZERO), -_change(p, mapping)["other_comprehensive_reserve"]
    return [
        row("net_profit", ("صافي ربح (خسارة) الفترة", "Net profit (loss) for the period"), net, parts=[Part("figure", "net_profit")]),
        row("other_comprehensive", ("الدخل الشامل الآخر", "Other comprehensive income"), other, lines=["other_comprehensive_reserve"], parts=change("other_comprehensive_reserve")),
        row("total_comprehensive", ("إجمالي الدخل الشامل للفترة", "Total comprehensive income for the period"), net + other, "total"),
    ]


EQUITY_COLUMNS = ("capital", "statutory_reserve", "other_reserves", "other_comprehensive_reserve", "partners_current", "retained_earnings")


def _entries(p: Period, kind: str, line: str | None = None) -> Decimal:
    return sum((e.amount for e in p.entries if e.kind == kind and line in (None, e.from_line)), ZERO)


_UNEXPLAINED = [*change("retained_earnings", "statutory_reserve", "other_reserves"), *(Part("entry", k) for k in EQUITY_KINDS)]


def unexplained_equity(p: Period, mapping: dict[str, str]) -> Decimal:
    """Movement recorded directly in retained earnings that nobody has explained yet, credit-positive."""
    d = _change(p, mapping)
    return -d["retained_earnings"] - d["statutory_reserve"] - d["other_reserves"] + sum((_entries(p, k) for k in EQUITY_KINDS), ZERO)


def changes_in_equity(p: Period, mapping: dict[str, str], keep: Keep = NONE) -> dict | None:
    r = results(p, mapping)
    if r is None or p.start is None:
        return None
    start, end, d = figures(p.start, mapping), figures(p.end, mapping), _change(p, mapping)

    def balance(f: Figures) -> dict[str, Decimal]:
        out = {c: -f.position.get(c, ZERO) for c in EQUITY_COLUMNS}
        out["retained_earnings"] += f.profit_ytd
        return out

    opening, closing = balance(start), balance(end)
    capitalised = _entries(p, "capitalised")
    moves = [
        ("opening", ("الرصيد في بداية الفترة", "Balance at the start of the period"), opening, "subtotal"),
        ("net_profit", ("صافي ربح (خسارة) الفترة", "Net profit (loss) for the period"), {"retained_earnings": sum(r.values(), ZERO)}, "line"),
        ("other_comprehensive", ("الدخل الشامل الآخر", "Other comprehensive income"), {"other_comprehensive_reserve": -d["other_comprehensive_reserve"]}, "line"),
        ("to_reserve", ("محول إلى الاحتياطيات", "Transfer to reserves"), {"statutory_reserve": -d["statutory_reserve"], "other_reserves": -d["other_reserves"], "retained_earnings": d["statutory_reserve"] + d["other_reserves"]}, "line"),
        ("dividends", ("توزيعات أرباح", "Dividends"), {"retained_earnings": -_entries(p, "dividends")}, "line"),
        ("prior_year", ("تسويات سنوات سابقة", "Prior-year adjustments"), {"retained_earnings": -_entries(p, "prior_year")}, "line"),
        ("capitalised", ("أرباح محولة إلى رأس المال", "Profits transferred to capital"), {"capital": capitalised, "retained_earnings": -capitalised}, "line"),
        ("capital_change", ("زيادة (تخفيض) رأس المال", "Capital increase (decrease)"), {"capital": -d["capital"] - capitalised}, "line"),
        ("partners_change", ("حركة جاري الشركاء", "Movement in partners' current accounts"), {"partners_current": -d["partners_current"]}, "line"),
        ("unexplained", ("حركة على الأرباح المبقاة تحتاج توضيحًا", "Movement in retained earnings that needs explaining"), {"retained_earnings": unexplained_equity(p, mapping)}, "warning"),
        ("closing", ("الرصيد في نهاية الفترة", "Balance at the end of the period"), closing, "total"),
    ]  # fmt: skip
    balances = lambda source: [*(Part(source, c, -1) for c in EQUITY_COLUMNS), Part("figure", f"profit_ytd_{source}")]
    parts = {
        "opening": balances("start"), "closing": balances("end"), "net_profit": [Part("figure", "net_profit")],
        "other_comprehensive": change("other_comprehensive_reserve"), "partners_change": change("partners_current"),
        "to_reserve": change("statutory_reserve", "other_reserves"),
        "dividends": [Part("entry", "dividends", -1)], "prior_year": [Part("entry", "prior_year", -1)],
        "capital_change": [*change("capital"), Part("entry", "capitalised", -1)], "unexplained": _UNEXPLAINED,
    }  # fmt: skip
    rows = []
    for key, title, values, kind in moves:
        moved = any(values.values()) or key == "net_profit" or any(x.key in keep for x in parts.get(key, ()))
        if kind in ("line", "warning") and not moved:
            continue
        cells = {c: values.get(c, ZERO) for c in EQUITY_COLUMNS}
        rows.append(row(key, title, sum(cells.values(), ZERO), kind, entries=[e.id for e in p.entries if e.kind == key], parts=parts.get(key, ())) | {"cells": cells})
    columns = [c for c in EQUITY_COLUMNS if c in keep or any(x["cells"][c] for x in rows)]
    return {"columns": [{"key": c, "ar": LINES[c].ar, "en": LINES[c].en} for c in columns], "rows": rows}


def _disposals(p: Period, mapping: dict[str, str]) -> Decimal | None:
    """Carrying amount of assets disposed of: cost taken out less the depreciation taken out with it."""
    if p.movements is None:
        return None
    cost = sum((c for a, (_, c) in p.movements.items() if mapping.get(a) == "ppe_cost"), ZERO)
    depreciation = sum((d for a, (d, _) in p.movements.items() if mapping.get(a) == "ppe_depreciation"), ZERO)
    return cost - depreciation if cost >= depreciation else None


# Balance sheet rows whose change is an operating cash flow, in the order shown
WORKING_CAPITAL = (
    ("inventory", ("المخزون", "Inventories"), ("inventory_cost", "inventory_allowance")),
    ("biological", ("الأصول الحيوية", "Biological assets"), ("biological_current", "biological_non_current")),
    ("receivables", ("العملاء", "Trade receivables"), ("receivables_gross", "receivables_allowance", "supplier_advances_allowance")),
    ("due_from_related", ("مستحق من أطراف ذات علاقة", "Due from related parties"), ("due_from_related",)),
    ("prepayments", ("مصروفات مدفوعة مقدمًا وأرصدة مدينة أخرى", "Prepayments and other receivables"), ("prepayments", "supplier_advances_gross", "tax_receivable", "other_current_assets")),
    ("other_non_current_assets", ("أصول غير متداولة أخرى", "Other non-current assets"), ("other_non_current_assets",)),
    ("trade_payables", ("الموردون", "Trade payables"), ("trade_payables",)),
    ("accruals", ("مصروفات مستحقة والتزامات أخرى", "Accruals and other liabilities"), ("accruals", "vat_payable", "provisions", "other_current_liabilities", "other_non_current_liabilities")),
    ("customer_advances", ("دفعات مقدمة من العملاء", "Advances from customers"), ("customer_advances",)),
    ("due_to_related", ("مستحق إلى أطراف ذات علاقة", "Due to related parties"), ("due_to_related",)),
    ("end_of_service", ("التزامات منافع الموظفين", "Employee benefit obligations"), ("end_of_service", "other_comprehensive_reserve")),
)  # fmt: skip


def between(e_id: str, from_line: str, to_line: str, amount: Decimal) -> list[Entry]:
    """A transaction without cash: `to_line` was debited and `from_line` credited."""
    return [Entry(e_id, NON_CASH, amount, to_line), Entry(e_id, NON_CASH, -amount, from_line)]


def non_cash(parts: list[Part]) -> list[Part]:
    """What moved these balances without cash, taken back out of their change."""
    return [Part("entry", NON_CASH, 1, x.key) for x in parts if x.source == "end" and x.sign < 0]


def owed_row(line: str) -> str | None:
    """The operating row an amount owed for assets, or by their buyers, would otherwise distort."""
    return next((key for key, _, lines in WORKING_CAPITAL if line in lines and line in LINES), None)


def _terms(p: Period, mapping: dict[str, str], r: dict[str, Decimal]):
    """Reads one part of a figure. The split of partners that only one date has is left out, as it is no movement."""
    end, start = (figures(s, mapping).position for s in comparable(p.end, p.start))
    debit, credit = (by_line({a: v[i] for a, v in (p.movements or {}).items()}, mapping) for i in (0, 1))
    figure = {"profit_before_zakat": _sum(r, *BEFORE_ZAKAT)}

    def value(x: Part) -> Decimal:
        if x.source == "entry":
            return x.sign * _entries(p, x.key, x.line)
        return x.sign * {"end": end, "start": start, "debit": debit, "credit": credit, "result": r, "figure": figure}[x.source].get(x.key, ZERO)

    return lambda parts: sum(map(value, parts), ZERO)


def cash_flows(p: Period, mapping: dict[str, str], keep: Keep = NONE) -> list[dict] | None:
    """Indirect method. The rows add up to the change in cash because every other balance change is used exactly once.

    What was bought, sold or borrowed without cash moves between rows by the user's answers, never the total.
    """
    r = results(p, mapping)
    if r is None or p.start is None:
        return None
    total_of = _terms(p, mapping, r)
    rows: list[dict] = []
    totals: dict[str, Decimal] = {}

    def add(key: str, title: tuple[str, str], parts: list[Part], kind: str = "line", always: bool = False) -> Decimal:
        value = total_of(parts)
        if value or always or any(x.key in keep for x in parts):
            used = {(x.key, x.line) for x in parts if x.source == "entry"}
            entries = [e.id for e in p.entries if (e.kind, None) in used or (e.kind, e.from_line) in used]
            lines = dict.fromkeys(x.key for x in parts if x.source not in ("entry", "figure"))
            rows.append(row(key, title, value, kind, lines=lines, entries=dict.fromkeys(entries), parts=parts))
        return value

    def section(name: str, heading: tuple[str, str], total: tuple[str, str], items: list[tuple]) -> None:
        rows.append(row(name, heading, None, "heading"))
        totals[name] = sum((add(f"cf_{key}", title, [*parts, *non_cash(parts)], always=key == "profit_before_zakat") for key, title, parts in items), ZERO)
        rows.append(row(f"net_{name}", total, totals[name], "subtotal"))

    owned_lines = ("cost_of_sales_depreciation", "selling_depreciation", "admin_depreciation")
    rou_lines = ("cost_of_sales_rou", "selling_rou", "admin_rou")
    asset_lines = ("ppe_cost", "ppe_depreciation", "cwip", "intangibles_cost", "intangibles_amortisation")
    # Purchases less the carrying amount disposed of; what is still owed for them has not been paid
    bought = [*change(*asset_lines), *result(*owned_lines), Part("entry", "asset_payables"), Part("entry", "asset_financed")]
    sold = [*result("disposal_gain"), Part("entry", "asset_receivables", -1)]
    if _disposals(p, mapping) is None:
        investing = [("capex_net", ("شراء ممتلكات وآلات ومعدات، بعد خصم متحصلات البيع", "Purchase of property, plant and equipment, net of sale proceeds"), [*bought, *sold])]
    else:
        gone = lambda sign: [Part("credit", "ppe_cost", sign), Part("debit", "ppe_depreciation", -sign)]
        investing = [
            ("capex", ("شراء ممتلكات وآلات ومعدات ومشروعات", "Purchase of property, plant and equipment and projects"), [*bought, *gone(-1)]),
            ("proceeds", ("متحصلات من بيع ممتلكات وآلات ومعدات", "Proceeds from sale of property, plant and equipment"), [*gone(1), *sold]),
        ]
    investing += [
        ("investments", ("استثمارات", "Investments"), [*change("investments"), *result("associates_share")]),
        ("finance_income", ("إيرادات تمويل محصلة", "Finance income received"), result("finance_income")),
    ]
    working = []
    for key, title, lines in WORKING_CAPITAL:
        parts = change(*lines)
        if key == "receivables":
            parts += result("credit_losses")
        if key == "biological":  # what is left is what was bought, reared, sold and lost
            parts += result("biological_gain")
        parts += [Part("entry", "interest_payables", -1, x) for x in lines]
        parts += [Part("entry", "asset_payables", -1, x) for x in lines] + [Part("entry", "asset_receivables", 1, x) for x in lines]
        working.append((f"wc_{key}", title, parts))
    section(
        "operating",
        ("التدفقات النقدية من الأنشطة التشغيلية", "Cash flows from operating activities"),
        ("صافي النقد من الأنشطة التشغيلية", "Net cash from operating activities"),
        [
            ("profit_before_zakat", ("الربح قبل الزكاة", "Profit before zakat"), [Part("figure", "profit_before_zakat")]),
            ("depreciation", ("استهلاك وإطفاء", "Depreciation and amortisation"), result(*owned_lines, *rou_lines, sign=-1)),
            ("credit_losses", ("خسائر (عكس خسائر) ائتمانية متوقعة", "Expected credit losses (reversal)"), result("credit_losses", sign=-1)),
            ("disposal_gain", ("(أرباح) خسائر بيع ممتلكات وآلات ومعدات", "(Gain) loss on disposal of property, plant and equipment"), result("disposal_gain", sign=-1)),
            ("biological_gain", ("(أرباح) خسائر التغير في القيمة العادلة للأصول الحيوية", "(Gain) loss from changes in fair value of biological assets"), result("biological_gain", sign=-1)),
            ("associates_share", ("الحصة في نتائج شركات زميلة ومشاريع مشتركة", "Share of results of associates and joint ventures"), result("associates_share", sign=-1)),
            ("finance_cost", ("تكاليف تمويل", "Finance costs"), result("finance_cost_paid", sign=-1)),
            ("lease_interest", ("فائدة التزامات عقود الإيجار", "Interest on lease liabilities"), result("finance_cost_lease", sign=-1)),
            ("finance_income_out", ("إيرادات تمويل", "Finance income"), result("finance_income", sign=-1)),
            *working,
            ("prior_year", ("تسويات سنوات سابقة", "Prior-year adjustments"), [Part("entry", "prior_year", -1)]),
            ("unexplained", ("حركة على الأرباح المبقاة تحتاج توضيحًا", "Movement in retained earnings that needs explaining"), _UNEXPLAINED),
            ("interest_paid", ("تكاليف تمويل مدفوعة", "Finance costs paid"), [*result("finance_cost_paid"), Part("entry", "interest_payables")]),
            ("zakat_paid", ("زكاة مدفوعة", "Zakat paid"), [*result("zakat"), *change("zakat_payable")]),
        ],
    )  # fmt: skip
    section(
        "investing",
        ("التدفقات النقدية من الأنشطة الاستثمارية", "Cash flows from investing activities"),
        ("صافي النقد من الأنشطة الاستثمارية", "Net cash from investing activities"),
        investing,
    )
    borrowed = [*change("loans_current", "loans_non_current"), Part("entry", "asset_financed", -1)]
    if any(e.kind == "loans_received" for e in p.entries):
        loans = [
            ("loans_received", ("متحصلات من قروض", "Proceeds from loans"), [Part("entry", "loans_received")]),
            ("loans_repaid", ("سداد قروض", "Repayment of loans"), [*borrowed, Part("entry", "loans_received", -1)]),
        ]
    else:
        loans = [("loans", ("قروض، بالصافي", "Loans, net"), borrowed)]
    # New, changed and ended contracts move the asset and the liability together, and no cash
    contracts = [*change("rou_cost", "rou_depreciation"), *result(*rou_lines)]
    section(
        "financing",
        ("التدفقات النقدية من الأنشطة التمويلية", "Cash flows from financing activities"),
        ("صافي النقد من الأنشطة التمويلية", "Net cash from financing activities"),
        [
            *loans,
            ("leases", ("مدفوعات عقود الإيجار", "Lease payments"), [*change("lease_current", "lease_non_current"), *result("finance_cost_lease"), *contracts]),
            ("dividends", ("توزيعات أرباح مدفوعة", "Dividends paid"), [Part("entry", "dividends", -1), *change("dividends_payable")]),
            ("capital", ("زيادة (تخفيض) رأس المال", "Capital increase (decrease)"), [*change("capital"), Part("entry", "capitalised", -1)]),
            ("partners", ("جاري الشركاء، بالصافي", "Partners' current accounts, net"), change("partners_current")),
        ],
    )  # fmt: skip
    moved = sum(totals.values(), ZERO)
    rows.append(row("cash_change", ("صافي التغير في النقد", "Net change in cash"), moved, "subtotal"))
    opening = add("cash_start", ("النقد في بداية الفترة", "Cash at the start of the period"), [Part("start", "cash")], always=True)
    rows.append(row("cash_end", ("النقد في نهاية الفترة", "Cash at the end of the period"), opening + moved, "total", lines=["cash"], parts=[Part("end", "cash")]))
    # IAS 7.43: what was bought or financed without cash is disclosed outside the statement
    apart = [
        ("nc_leases", ("إضافات أصول حق الاستخدام، بعد خصم العقود المنتهية", "Additions to right-of-use assets, less contracts ended"), [replace(x, sign=-x.sign) for x in [*contracts, *non_cash(contracts)]]),
        ("nc_asset_payables", ("زيادة (نقص) المستحق لموردي الأصول", "Increase (decrease) in amounts owed for assets"), [Part("entry", "asset_payables")]),
        ("nc_asset_receivables", ("زيادة (نقص) المتبقي على مشتري الأصول", "Increase (decrease) in amounts owed by buyers of assets"), [Part("entry", "asset_receivables")]),
        ("nc_asset_financed", ("أصول موّلها قرض مباشرة", "Assets financed directly by a loan"), [Part("entry", "asset_financed")]),
    ]  # fmt: skip
    # Both sides of the rest, each as its own statement shows it: an asset or a liability that grew is positive
    apart += [
        (f"nc_move_{x}", (LINES[x].ar, LINES[x].en), [Part("entry", NON_CASH, 1 if LINES[x].block.endswith("assets") else -1, x)])
        for x in LINES if any(e.kind == NON_CASH and e.from_line == x for e in p.entries)
    ]  # fmt: skip
    if any(total_of(parts) or any(x.key in keep for x in parts) for _, _, parts in apart):
        rows.append(row("non_cash", ("معاملات غير نقدية، ليست ضمن المبالغ أعلاه", "Non-cash transactions, not included above"), None, "heading"))
        for key, title, parts in apart:
            add(key, title, parts)
    return rows
