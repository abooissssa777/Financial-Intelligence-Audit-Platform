"""Deterministic financial statements from account balances.

Pure functions: no database, no network, no AI. Every balance here is debit-positive; signs change only on presentation.
A figure that the source cannot support is None and is named in `issues`. It is never estimated.
"""

from collections import defaultdict
from dataclasses import dataclass, field, replace
from decimal import Decimal

from .lines import LINES, POSITION_BLOCKS, face_title

ZERO = Decimal(0)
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


@dataclass(frozen=True)
class Entry:
    """A documented decision by a user. It changes presentation only, never a posted balance."""

    id: str
    kind: str  # "reclass", "customers", "suppliers" (from the partner balances) or one of EQUITY_KINDS
    amount: Decimal  # reclass: moved from one line to another. Equity kinds: positive reduces retained earnings
    from_line: str | None = None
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
    entries: list[Entry] = field(default_factory=list)  # equity kinds dated within the period


@dataclass
class Figures:
    position: dict[str, Decimal]  # line -> net, debit-positive, after reclassification
    profit_ytd: Decimal  # credit-positive


def row(key: str, title: tuple[str, str], value, kind: str = "line", lines=(), entries=()) -> dict:
    return {"key": key, "ar": title[0], "en": title[1], "value": value, "kind": kind, "lines": list(lines), "entries": list(entries)}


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


def position(s: Snapshot, mapping: dict[str, str]) -> list[dict]:
    """Statement of financial position."""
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
            if value or entries or any(f.position.get(m) for m in members):
                rows.append(row(face, face_title(face), value, lines=members, entries=entries))
        if block == "equity":
            total += f.profit_ytd
            if f.profit_ytd:
                rows.append(row("profit_ytd", ("ربح (خسارة) السنة حتى تاريخه", "Profit (loss) for the year to date"), f.profit_ytd))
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


OPERATING = ("revenue", "cost_of_sales", "selling", "admin", "credit_losses", "other_income", "other_expenses")
BEFORE_ZAKAT = (*OPERATING, "finance_income", "finance_cost")


def profit_or_loss(p: Period, mapping: dict[str, str]) -> list[dict] | None:
    r = results(p, mapping)
    if r is None:
        return None
    rows = []

    def add(*faces: str) -> None:
        for face in faces:
            members = [x.code for x in LINES.values() if x.face == face]
            if any(r.get(m) for m in members) or face in ("revenue", "cost_of_sales"):
                rows.append(row(face, face_title(face), _sum(r, face), lines=members))

    add("revenue", "cost_of_sales")
    rows.append(row("gross_profit", ("إجمالي الربح", "Gross profit"), _sum(r, "revenue", "cost_of_sales"), "subtotal"))
    add("selling", "admin", "credit_losses", "other_income", "other_expenses")
    rows.append(row("operating_profit", ("الربح من العمليات", "Operating profit"), _sum(r, *OPERATING), "subtotal"))
    add("finance_income", "finance_cost")
    rows.append(row("profit_before_zakat", ("الربح قبل الزكاة", "Profit before zakat"), _sum(r, *BEFORE_ZAKAT), "subtotal"))
    add("zakat")
    rows.append(row("net_profit", ("صافي ربح (خسارة) الفترة", "Net profit (loss) for the period"), sum(r.values(), ZERO), "total"))
    return rows


def _change(p: Period, mapping: dict[str, str]) -> dict[str, Decimal]:
    end, start = (figures(s, mapping).position for s in comparable(p.end, p.start))
    return defaultdict(lambda: ZERO, {k: end.get(k, ZERO) - start.get(k, ZERO) for k in {*end, *start}})


def comprehensive_income(p: Period, mapping: dict[str, str]) -> list[dict] | None:
    r = results(p, mapping)
    if r is None or p.start is None:
        return None
    net, other = sum(r.values(), ZERO), -_change(p, mapping)["other_comprehensive_reserve"]
    return [
        row("net_profit", ("صافي ربح (خسارة) الفترة", "Net profit (loss) for the period"), net),
        row("other_comprehensive", ("الدخل الشامل الآخر", "Other comprehensive income"), other, lines=["other_comprehensive_reserve"]),
        row("total_comprehensive", ("إجمالي الدخل الشامل للفترة", "Total comprehensive income for the period"), net + other, "total"),
    ]


EQUITY_COLUMNS = ("capital", "statutory_reserve", "other_reserves", "other_comprehensive_reserve", "partners_current", "retained_earnings")


def _entries(p: Period, kind: str) -> Decimal:
    return sum((e.amount for e in p.entries if e.kind == kind), ZERO)


def unexplained_equity(p: Period, mapping: dict[str, str]) -> Decimal:
    """Movement recorded directly in retained earnings that nobody has explained yet, credit-positive."""
    d = _change(p, mapping)
    return -d["retained_earnings"] - d["statutory_reserve"] - d["other_reserves"] + sum((_entries(p, k) for k in EQUITY_KINDS), ZERO)


def changes_in_equity(p: Period, mapping: dict[str, str]) -> dict | None:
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
    rows = []
    for key, title, values, kind in moves:
        if kind in ("line", "warning") and not any(values.values()) and key != "net_profit":
            continue
        cells = {c: values.get(c, ZERO) for c in EQUITY_COLUMNS}
        rows.append(row(key, title, sum(cells.values(), ZERO), kind, entries=[e.id for e in p.entries if e.kind == key]) | {"cells": cells})
    columns = [c for c in EQUITY_COLUMNS if any(x["cells"][c] for x in rows)]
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


def cash_flows(p: Period, mapping: dict[str, str]) -> list[dict] | None:
    """Indirect method. The rows add up to the change in cash because every other balance change is used exactly once."""
    r = results(p, mapping)
    if r is None or p.start is None:
        return None
    d = _change(p, mapping)
    start = figures(p.start, mapping).position
    rows: list[dict] = []
    totals: dict[str, Decimal] = {}

    def section(name: str, heading: tuple[str, str], total: tuple[str, str], items: list[tuple]) -> None:
        rows.append(row(name, heading, None, "heading"))
        for key, title, value, lines in items:
            if value or key == "profit_before_zakat":
                rows.append(row(f"cf_{key}", title, value, lines=lines))
        totals[name] = sum((i[2] for i in items), ZERO)
        rows.append(row(f"net_{name}", total, totals[name], "subtotal"))

    owned_lines = ("cost_of_sales_depreciation", "selling_depreciation", "admin_depreciation")
    rou_lines = ("cost_of_sales_rou", "selling_rou", "admin_rou")
    owned_charge, rou_charge = (-sum((r[k] for k in keys), ZERO) for keys in (owned_lines, rou_lines))
    credit_loss, gain, lease_interest = -r["credit_losses"], r["disposal_gain"], -r["finance_cost_lease"]
    disposed = _disposals(p, mapping)
    owned = d["ppe_cost"] + d["ppe_depreciation"] + d["cwip"] + d["intangibles_cost"] + d["intangibles_amortisation"]
    spent = -(owned + owned_charge)  # purchases less the carrying amount disposed of
    investing: list[tuple] = []
    asset_lines = ["ppe_cost", "ppe_depreciation", "cwip", "intangibles_cost", "intangibles_amortisation"]
    if disposed is None:
        investing.append(("capex_net", ("شراء ممتلكات وآلات ومعدات، بعد خصم متحصلات البيع", "Purchase of property, plant and equipment, net of sale proceeds"), spent + gain, [*asset_lines, "disposal_gain"]))
    else:
        investing.append(("capex", ("شراء ممتلكات وآلات ومعدات ومشروعات", "Purchase of property, plant and equipment and projects"), spent - disposed, asset_lines))
        investing.append(("proceeds", ("متحصلات من بيع ممتلكات وآلات ومعدات", "Proceeds from sale of property, plant and equipment"), disposed + gain, ["disposal_gain"]))
    investing.append(("investments", ("استثمارات", "Investments"), -d["investments"], ["investments"]))
    investing.append(("finance_income", ("إيرادات تمويل محصلة", "Finance income received"), r["finance_income"], ["finance_income"]))

    working = []
    for key, title, lines in WORKING_CAPITAL:
        value = -sum((d[x] for x in lines), ZERO)
        if key == "receivables":
            value -= credit_loss
        if key == "end_of_service":  # actuarial gains and losses never passed through cash
            value = -d["end_of_service"] - d["other_comprehensive_reserve"]
        working.append((f"wc_{key}", title, value, lines))
    section(
        "operating",
        ("التدفقات النقدية من الأنشطة التشغيلية", "Cash flows from operating activities"),
        ("صافي النقد من الأنشطة التشغيلية", "Net cash from operating activities"),
        [
            ("profit_before_zakat", ("الربح قبل الزكاة", "Profit before zakat"), _sum(r, *BEFORE_ZAKAT), []),
            ("depreciation", ("استهلاك وإطفاء", "Depreciation and amortisation"), owned_charge + rou_charge, [*owned_lines, *rou_lines]),
            ("credit_losses", ("خسائر (عكس خسائر) ائتمانية متوقعة", "Expected credit losses (reversal)"), credit_loss, ["credit_losses"]),
            ("disposal_gain", ("(أرباح) خسائر بيع ممتلكات وآلات ومعدات", "(Gain) loss on disposal of property, plant and equipment"), -gain, ["disposal_gain"]),
            ("lease_interest", ("فائدة التزامات عقود الإيجار", "Interest on lease liabilities"), lease_interest, ["finance_cost_lease"]),
            ("finance_income_out", ("إيرادات تمويل", "Finance income"), -r["finance_income"], ["finance_income"]),
            *working,
            ("prior_year", ("تسويات سنوات سابقة", "Prior-year adjustments"), -_entries(p, "prior_year"), ["retained_earnings"]),
            ("unexplained", ("حركة على الأرباح المبقاة تحتاج توضيحًا", "Movement in retained earnings that needs explaining"), unexplained_equity(p, mapping), ["retained_earnings"]),
            ("zakat_paid", ("زكاة مدفوعة", "Zakat paid"), r["zakat"] - d["zakat_payable"], ["zakat", "zakat_payable"]),
        ],
    )  # fmt: skip
    section(
        "investing",
        ("التدفقات النقدية من الأنشطة الاستثمارية", "Cash flows from investing activities"),
        ("صافي النقد من الأنشطة الاستثمارية", "Net cash from investing activities"),
        investing,
    )
    rou = d["rou_cost"] + d["rou_depreciation"] + rou_charge  # new, changed and ended contracts: no cash moves
    lease = -(d["lease_current"] + d["lease_non_current"]) - lease_interest - rou
    section(
        "financing",
        ("التدفقات النقدية من الأنشطة التمويلية", "Cash flows from financing activities"),
        ("صافي النقد من الأنشطة التمويلية", "Net cash from financing activities"),
        [
            ("loans", ("قروض، بالصافي", "Loans, net"), -d["loans_current"] - d["loans_non_current"], ["loans_current", "loans_non_current"]),
            ("leases", ("مدفوعات عقود الإيجار", "Lease payments"), lease, ["lease_current", "lease_non_current", "rou_cost", "rou_depreciation"]),
            ("dividends", ("توزيعات أرباح مدفوعة", "Dividends paid"), -_entries(p, "dividends") - d["dividends_payable"], ["dividends_payable"]),
            ("capital", ("زيادة (تخفيض) رأس المال", "Capital increase (decrease)"), -d["capital"] - _entries(p, "capitalised"), ["capital"]),
            ("partners", ("جاري الشركاء، بالصافي", "Partners' current accounts, net"), -d["partners_current"], ["partners_current"]),
        ],
    )  # fmt: skip
    change = sum(totals.values(), ZERO)
    rows.append(row("cash_change", ("صافي التغير في النقد", "Net change in cash"), change, "subtotal"))
    rows.append(row("cash_start", ("النقد في بداية الفترة", "Cash at the start of the period"), start.get("cash", ZERO), lines=["cash"]))
    rows.append(row("cash_end", ("النقد في نهاية الفترة", "Cash at the end of the period"), start.get("cash", ZERO) + change, "total", lines=["cash"]))
    return rows
