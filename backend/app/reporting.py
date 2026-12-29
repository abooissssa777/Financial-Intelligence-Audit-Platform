"""Collects posted balances and the user's confirmed decisions, and hands them to the statements engine."""

import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from .engine import partners
from .engine import statements as st
from .engine.analysis import row_change
from .engine.chart import STORED, Chart
from .engine.lines import LINES, differs, face_title, is_animal
from .engine.numbers import fold, money
from .engine.trial_balance import SourceRow
from .models import (
    Account,
    Company,
    FiscalPeriod,
    FiscalYear,
    ImportBatch,
    PartnerBalance,
    PartnerBalanceLine,
    PartnerPlacement,
    StatementEntry,
    TrialBalance,
    TrialBalanceLine,
)

ZERO = Decimal(0)
DAY = timedelta(days=1)


@dataclass
class Tb:
    id: uuid.UUID
    batch_id: uuid.UUID
    filename: str
    scope: str
    starts: date  # first day its movements cover
    ends: date
    year_start: date
    opening: dict[str, Decimal] | None = None
    closing: dict[str, Decimal] = field(default_factory=dict)
    movement: dict[str, tuple[Decimal, Decimal]] | None = None
    rows: dict[str, str] = field(default_factory=dict)  # account id -> source row


@dataclass
class Partners:
    kind: str
    batch_id: uuid.UUID
    lines: list[tuple[str, Decimal, str]]  # name, balance, source row


@dataclass
class Ageing:
    """What customers owed at one date, spread over the days it was overdue."""

    batch_id: uuid.UUID
    bands: list[dict]
    lines: list[tuple[str, Decimal, list[Decimal], str]]  # name, balance, amount in each band, source row


def _year_back(d: date) -> date:
    """The same day a year earlier, keeping month ends on month ends."""
    after = d + DAY
    return after.replace(year=after.year - 1) - DAY


_ASSETS = ("non_current_assets", "current_assets")
_LIABILITIES = ("non_current_liabilities", "current_liabilities")


# Where balances on the wrong side of a line belong: IAS 1 does not let assets and liabilities be offset
OTHER_SIDE = {
    "receivables_gross": "customer_advances", "due_from_related": "due_to_related", "prepayments": "accruals", "supplier_advances_gross": "trade_payables",
    "tax_receivable": "vat_payable", "other_current_assets": "other_current_liabilities", "trade_payables": "supplier_advances_gross", "accruals": "prepayments",
    "customer_advances": "receivables_gross", "due_to_related": "due_from_related", "vat_payable": "tax_receivable", "zakat_payable": "tax_receivable",
    "other_current_liabilities": "other_current_assets", "other_non_current_assets": "other_non_current_liabilities", "other_non_current_liabilities": "other_non_current_assets",
}  # fmt: skip
NOT_CASH = ("cash", "retained_earnings", "statutory_reserve", "other_reserves", "other_comprehensive_reserve")  # cash itself, and what has its own explanations


def _issue(code: str, severity: str = "warning", **params) -> dict:
    return {"code": code, "severity": severity, "field": None, "params": params}


def used_accounts(db: Session, company_id: uuid.UUID) -> set[uuid.UUID] | None:
    """Accounts with a balance or movement in any approved trial balance, or None before the first one."""
    if not db.scalar(select(TrialBalance.id).where(TrialBalance.company_id == company_id, TrialBalance.is_active).limit(1)):
        return None
    amounts = [getattr(TrialBalanceLine, f"{g}_{s}") for g in ("opening", "movement", "closing") for s in ("debit", "credit")]
    carried = select(TrialBalanceLine.account_id).join(TrialBalance, TrialBalance.id == TrialBalanceLine.trial_balance_id).where(
        TrialBalance.company_id == company_id, TrialBalance.is_active, or_(*(func.coalesce(a, 0) != 0 for a in amounts)),
    )  # fmt: skip
    return set(db.scalars(carried))


def placements(accounts: list[Account]) -> list[dict]:
    """The stored chart read the way an imported one is, so both propose the same lines."""
    rows = [
        SourceRow(n, {"code": a.code, "name_ar": a.name_ar, "name_en": a.name_en, "group": a.group_name}, raw=[a.code, a.name_ar or a.name_en])
        for n, a in enumerate(accounts)
    ]  # fmt: skip
    ids = {a.code: a.id for a in accounts}
    chart_ = Chart(rows, {a.code: {f: getattr(a, f) for f in STORED} for a in accounts}, {"code", "name_ar", "name_en", "group"})
    return [p | {"id": ids[p["code"]]} for p in chart_.placements()]


def is_suspense(a: Account) -> bool:
    """An account that should be empty once its entries are finished."""
    names = f"{fold(a.name_ar)} {fold(a.name_en)}"
    return any(w in names for w in ("قيد الافتتاحي", "قيد افتتاحي", "معلق", "opening entry", "suspense"))


class Books:
    """Everything posted for one company that the statements can draw on."""

    def __init__(self, db: Session, company: Company):
        self.company = company
        self.accounts = {str(a.id): a for a in db.scalars(select(Account).where(Account.company_id == company.id))}
        self.mapping = {i: a.statement_line for i, a in self.accounts.items() if a.statement_line}
        self.years = list(
            db.scalars(
                select(FiscalYear).options(selectinload(FiscalYear.periods))
                .where(FiscalYear.company_id == company.id).order_by(FiscalYear.start_date.desc())
            )
        )  # fmt: skip
        self.tbs = self._trial_balances(db)
        self.ageing: dict[date, Ageing] = {}
        self.partners = self._partners(db)
        self.placements = {
            (p.kind, p.name): p.line
            for p in db.scalars(select(PartnerPlacement).where(PartnerPlacement.company_id == company.id))
        }
        self.entries = list(
            db.scalars(
                select(StatementEntry).where(StatementEntry.company_id == company.id, StatementEntry.cancelled_at.is_(None))
                .order_by(StatementEntry.as_of, StatementEntry.created_at)
            )
        )  # fmt: skip

    def _trial_balances(self, db: Session) -> dict[date, Tb]:
        starts = {y.id: y.start_date for y in self.years}
        found = {
            t.id: Tb(
                t.id, t.batch_id, t.batch.file.filename, t.movement_scope,
                t.period.start_date if t.movement_scope == "month" else starts[t.period.fiscal_year_id],
                t.period.end_date, starts[t.period.fiscal_year_id],
            )
            for t in db.scalars(
                select(TrialBalance)
                .options(joinedload(TrialBalance.period), joinedload(TrialBalance.batch).joinedload(ImportBatch.file))
                .where(TrialBalance.company_id == self.company.id, TrialBalance.is_active)
            )
        }  # fmt: skip
        for ln in db.scalars(select(TrialBalanceLine).where(TrialBalanceLine.trial_balance_id.in_(found))):
            t, a = found[ln.trial_balance_id], str(ln.account_id)
            t.closing[a] = ln.closing_debit - ln.closing_credit
            t.rows[a] = str(ln.source_row_id)
            if ln.opening_debit is not None:
                t.opening = t.opening or {}
                t.opening[a] = ln.opening_debit - ln.opening_credit
            if ln.movement_debit is not None:
                t.movement = t.movement or {}
                t.movement[a] = (ln.movement_debit, ln.movement_credit)
        return {t.ends: t for t in found.values()}

    def _partners(self, db: Session) -> dict[tuple[str, date], Partners]:
        found = {
            p.id: (p.kind, p.period.end_date, p.batch_id, p.bands)
            for p in db.scalars(
                select(PartnerBalance).options(joinedload(PartnerBalance.period))
                .where(PartnerBalance.company_id == self.company.id, PartnerBalance.is_active)
            )
        }  # fmt: skip
        self.ageing = {d: Ageing(b, bands, []) for _, d, b, bands in found.values() if bands}
        out = {(k, d): Partners(k, b, []) for k, d, b, bands in found.values() if not bands}
        for ln in db.scalars(
            select(PartnerBalanceLine).where(PartnerBalanceLine.partner_balance_id.in_(found)).order_by(PartnerBalanceLine.name)
        ):
            kind, day, _, bands = found[ln.partner_balance_id]
            if bands:
                self.ageing[day].lines.append((ln.name, ln.balance, ln.amounts, str(ln.source_row_id)))
                continue
            out[kind, day].lines.append((ln.name, ln.balance, str(ln.source_row_id)))
        return out

    # ---- which balances serve which date

    def has_profit(self, balances: dict[str, Decimal]) -> bool:
        return any(v and self.accounts[a].type in ("income", "expense") for a, v in balances.items())

    def opening_at(self, day: date, prefer: Tb | None = None) -> dict[str, Decimal] | None:
        """Balances at the end of `day`, from the opening column of a trial balance that starts the day after."""
        choices = [prefer] if prefer else []
        choices += sorted(self.tbs.values(), key=lambda t: t.ends)
        return next((t.opening for t in choices if t.starts == day + DAY and t.opening is not None), None)

    def snapshot(self, day: date, *, year_end: bool = False, prefer: Tb | None = None) -> st.Snapshot | None:
        """`year_end`: the day before a fiscal year starts, so income and expenses belong to the finished year."""
        closing = self.tbs[day].closing if day in self.tbs else None
        opening = self.opening_at(day, prefer)
        balances = (opening if opening is not None else closing) if year_end else (closing if closing is not None else opening)
        if balances is None:
            return None
        s = st.Snapshot(balances, self._reclasses(day, balances), closes_year=year_end)
        for kind in st.DUE_KINDS:
            if (e := self.answer(kind, day)) and (moved := st.due_within_year(s, self.mapping, str(e.id), kind, e.amount)):
                s.reclasses.append(moved)
        return s

    def answer(self, kind: str, day: date, starts: date | None = None) -> StatementEntry | None:
        """What the user said about a date, or about the whole of a period. None means nobody has said it."""
        return next((e for e in self.entries if (e.kind, e.as_of, e.starts) == (kind, day, starts)), None)

    def flow_answers(self, kind: str, start: date, end: date) -> list[StatementEntry]:
        """The answer for this period, or those of shorter periods that together cover it exactly. Otherwise none."""
        out = []
        while start <= end:
            inside = [e for e in self.entries if e.kind == kind and e.starts == start and e.as_of <= end]
            if not inside:
                return []
            out.append(max(inside, key=lambda e: e.as_of))
            start = out[-1].as_of + DAY
        return out

    def _about_cash(self, start: date, end: date) -> list[st.Entry]:
        out = []
        for kind in st.OWED_KINDS:
            before, after = self.answer(kind, start - DAY), self.answer(kind, end)
            if before and after:  # one date alone says nothing about the change
                out += [st.Entry(str(after.id), kind, after.amount, after.from_line), st.Entry(str(before.id), kind, -before.amount, before.from_line)]
        return out + [st.Entry(str(e.id), k, e.amount) for k in st.FLOW_KINDS for e in self.flow_answers(k, start, end)]

    def _reclasses(self, day: date, balances: dict[str, Decimal]) -> list[st.Entry]:
        out = [st.reclass(str(e.id), e.from_line, e.to_line, e.amount) for e in self.entries if e.kind == "reclass" and e.as_of == day]
        for kind in partners.OPPOSITE:
            detail = self.partners.get((kind, day))
            if not detail or self.partner_difference(kind, day, balances):
                continue
            moved: dict[str, Decimal] = {}
            for name, balance, _ in detail.lines:
                if self.is_opposite(kind, balance):
                    line = self.placements.get((kind, name), partners.OPPOSITE[kind][0])
                    moved[line] = moved.get(line, ZERO) + balance
            out += [st.Entry(f"{kind}:{line}", kind, v, partners.CONTROL_LINE[kind], line) for line, v in moved.items()]
        return out

    @staticmethod
    def is_opposite(kind: str, balance: Decimal) -> bool:
        return balance < 0 if kind == "customer_balances" else balance > 0

    def control(self, kind: str, balances: dict[str, Decimal]) -> Decimal:
        return sum((v for a, v in balances.items() if self.mapping.get(a) == partners.CONTROL_LINE[kind]), ZERO)

    def partner_difference(self, kind: str, day: date, balances: dict[str, Decimal]) -> Decimal:
        total = sum((b for _, b, _ in self.partners[kind, day].lines), ZERO)
        difference = total - self.control(kind, balances)
        return difference if abs(difference) > self.company.balance_tolerance else ZERO

    def movements(self, start: date, end: date) -> dict[str, tuple[Decimal, Decimal]] | None:
        """Debits and credits from `start` to `end`, when the trial balances cover exactly that."""
        t = self.tbs.get(end)
        if not t or t.movement is None:
            return None
        if t.starts == start:
            return t.movement
        if t.starts > start:  # monthly files add up
            before, sign = self.movements(start, t.starts - DAY), 1
        else:  # a year-to-date file less the one before it
            before, sign = self.movements(t.starts, start - DAY), -1
        if before is None:
            return None
        keys = {*t.movement, *before}
        zero = (ZERO, ZERO)
        return {k: tuple(a + sign * b for a, b in zip(t.movement.get(k, zero), before.get(k, zero), strict=True)) for k in keys}

    def period(self, start: date, end: date) -> st.Period | None:
        year = next((y for y in self.years if y.start_date <= start and end <= y.end_date), None)
        if not year or end not in self.tbs:
            return None
        at_year_start = start == year.start_date
        entries = [
            st.Entry(str(e.id), e.kind, e.amount) for e in self.entries if e.kind in st.EQUITY_KINDS and start <= e.as_of <= end
        ]
        for e in self.entries:
            if e.kind == st.NON_CASH and start <= e.as_of <= end:
                entries += st.between(str(e.id), e.from_line, e.to_line, e.amount)
        return st.Period(
            end=self.snapshot(end),
            start=self.snapshot(start - DAY, year_end=at_year_start, prefer=self.tbs[end] if at_year_start else None),
            start_is_year_start=at_year_start,
            movements=self.movements(start, end),
            entries=entries + self._about_cash(start, end),
        )

    # ---- choices offered to the user

    def options(self, approved: frozenset[tuple[date, date]] = frozenset()) -> list[dict]:
        out = []
        for y in self.years:
            ps = y.periods
            spans = [("annual", 1, ps[0], ps[-1])]
            spans += [("half", i // 6 + 1, ps[i], ps[i + 5]) for i in (0, 6)]
            spans += [("quarter", i // 3 + 1, ps[i], ps[i + 2]) for i in range(0, 12, 3)]
            spans += [("ytd", p.number, ps[0], p) for p in ps if p.number not in (3, 6, 12) and p.end_date in self.tbs]
            spans += [("month", p.number, p, p) for p in ps]
            periods = [self._option(*s) for s in spans]
            out.append({"year": y.name, "periods": [p | {"approved": (p["start"], p["end"]) in approved} for p in periods]})
        return out

    def _option(self, kind: str, number: int, first: FiscalPeriod, last: FiscalPeriod) -> dict:
        missing = [] if last.end_date in self.tbs else [last.end_date]
        if first.number > 1 and self.snapshot(first.start_date - DAY) is None:
            missing.insert(0, first.start_date - DAY)
        return {"kind": kind, "number": number, "start": first.start_date, "end": last.end_date, "missing": missing}


def _merge(columns: list[list[dict] | None]) -> list[dict]:
    """One row per key with a value for each column. A column that is not available stays None, never zero."""
    rows: list[dict] = []
    for n, column in enumerate(columns):
        at = 0
        for r in column or []:
            i = next((i for i, x in enumerate(rows) if x["key"] == r["key"]), None)
            if i is None:
                rows.insert(at, {**r, "values": [ZERO if c is not None else None for c in columns]})
                i = at
            else:
                rows[i]["entries"] = list(dict.fromkeys(rows[i]["entries"] + r["entries"]))
            rows[i]["values"][n] = r["value"]
            at = i + 1
    for r in rows:
        r.pop("value")
        r.pop("parts")
        r["values"] = [None if r["kind"] == "heading" else money(v) for v in r["values"]]
    return rows


def with_changes(report: dict) -> dict:
    """The report with each row's percentage change between its first two columns, by the same rule as the analysis.

    Added on the way out, never kept: an approved report stays exactly as it was approved.
    """
    if report["blocked"]:
        return report
    statements = dict(report["statements"])
    for key in ("position", "profit", "comprehensive", "cash_flows"):
        rows = []
        for r in statements[key]["rows"]:
            now, before = (None if v is None else Decimal(v) for v in r["values"][:2])
            rows.append(r | {"change_pct": money(row_change(r["kind"], now, before, profit=key == "profit")[1])})
        statements[key] = statements[key] | {"rows": rows}
    return report | {"statements": statements}


@dataclass
class Columns:
    """The periods and dates one report is made of."""

    now: st.Period
    before: st.Period | None  # the same period last year
    whole: st.Period | None  # the year to date, when the period starts later than the year
    other: st.Snapshot | None  # the comparative financial position
    other_day: date
    year_start: date

    def lines(self, mapping: dict[str, str]) -> set[str]:
        """Every line that has an account with a balance or a movement in any of them."""
        periods = [p for p in (self.now, self.before, self.whole) if p]
        balances = [s.accounts for p in periods for s in (p.start, p.end) if s] + ([self.other.accounts] if self.other else [])
        moved = [a for p in periods for a, v in (p.movements or {}).items() if any(v)]
        return {mapping[a] for a in [*(a for x in balances for a, v in x.items() if v), *moved]}


def columns(books: Books, start: date, end: date, compare: str) -> Columns | None:
    p = books.period(start, end)
    if p is None:
        return None
    year_start = books.tbs[end].year_start
    before = books.period(_year_back(start - DAY) + DAY, _year_back(end))
    whole = books.period(year_start, end) if start != year_start else None
    if compare == "year_end":
        return Columns(p, before, whole, (whole or p).start, year_start - DAY, year_start)
    return Columns(p, before, whole, before and before.end, _year_back(end), year_start)


def build(books: Books, start: date, end: date, compare: str = "year_end", every_line: bool = False) -> dict | None:
    """Every statement for one period with its comparatives, or None when there is no trial balance for its end.

    `compare` sets the date beside the financial position: "year_end", the end of the previous year as IAS 34 has it,
    or "last_year", the same date a year earlier. The other statements always compare with the same period last year.
    `every_line` also shows lines that have accounts and come to nothing.
    """
    c = columns(books, start, end, compare)
    if c is None:
        return None
    m = books.mapping
    p, before, whole, other, other_day, year_start = c.now, c.before, c.whole, c.other, c.other_day, c.year_start
    used = [s for x in (p, before, whole) if x for s in (x.end, x.start) if s] + ([other] if other else [])
    movements = [x.movements for x in (p, before) if x and x.movements]
    open_ = st.unmapped(used, {}, m).union(*(st.unmapped([], v, m) for v in movements))
    head = {"start": start, "end": end, "year_start": year_start, "compare": compare, "compare_day": other_day, "currency": books.company.base_currency}
    if open_:
        found = sorted((books.accounts[a] for a in open_), key=lambda a: a.code)
        return head | {
            "blocked": True, "final": False, "issues": [_issue("st_unmapped", "error", count=len(found))],
            "unmapped": [{"code": a.code, "name_ar": a.name_ar, "name_en": a.name_en} for a in found],
        }  # fmt: skip

    questions = _questions(books, c, start, end)
    issues = _check(books, p, before, other, end, other_day) + _unanswered(books, c, questions, end)
    period = {"kind": "period", "start": start, "end": end}
    earlier = {"kind": "period", "start": _year_back(start - DAY) + DAY, "end": _year_back(end)}
    flows = [period, earlier]
    keep = c.lines(m) if every_line else ()
    profit = [st.profit_or_loss(p, m, keep), before and st.profit_or_loss(before, m, keep)]
    profit_columns = list(flows)
    if whole:
        profit.append(st.profit_or_loss(whole, m, keep))
        profit_columns.append({"kind": "ytd", "start": year_start, "end": end})
    both = lambda f: [f(p, m, keep), before and f(before, m, keep)]
    comprehensive = both(st.comprehensive_income)
    has_other = any(r["key"] == "other_comprehensive" and r["value"] for c in comprehensive for r in c or [])
    statements = {
        "position": {
            "columns": [{"kind": "date", "end": end}, {"kind": "date", "end": other_day}],
            "rows": _merge([st.position(p.end, m, keep), other and st.position(other, m, keep)]),
        },
        "profit": {"columns": profit_columns, "rows": _merge(profit)},
        "comprehensive": {"columns": flows, "rows": _merge(comprehensive), "no_other": not has_other},
        "cash_flows": {"columns": flows, "rows": _merge(both(st.cash_flows))},
        "equity": {"columns": flows, "tables": [_equity(t) for t in both(st.changes_in_equity)]},
    }
    for key in ("position", "profit", "comprehensive", "cash_flows"):
        statements[key]["available"] = [any(r["values"][i] is not None for r in statements[key]["rows"]) for i in range(len(statements[key]["columns"]))]
    return head | {
        "blocked": False, "final": not any(i["severity"] in ("error", "warning") for i in issues), "issues": issues,
        "statements": statements, "accounts": _details(books, p, before, other),
        "entries": [entry_out(e) for e in books.entries if _year_back(start - DAY) <= e.as_of <= end],
        "partner_splits": _splits(books, p.end, end), "questions": questions,
    }  # fmt: skip


def entry_out(e: StatementEntry) -> dict:
    return {
        "id": str(e.id), "kind": e.kind, "starts": e.starts, "as_of": e.as_of, "amount": money(e.amount), "from_line": e.from_line,
        "to_line": e.to_line, "reason": e.reason,
    }  # fmt: skip


def _equity(table: dict | None) -> dict | None:
    if table is None:
        return None
    rows = [{k: v for k, v in r.items() if k != "parts"} | {"value": money(r["value"]), "cells": {k: money(v) for k, v in r["cells"].items()}} for r in table["rows"]]
    return table | {"rows": rows}


def _splits(books: Books, end: st.Snapshot, day: date) -> list[dict]:
    out = []
    for kind in partners.OPPOSITE:
        moved = [e for e in end.reclasses if e.kind == kind]
        if moved:
            out.append({
                "kind": kind, "net": money(books.control(kind, end.accounts)),
                "moved": [{"line": e.to_line, "amount": money(abs(e.amount))} for e in moved],
            })  # fmt: skip
    return out


def _check(books: Books, p: st.Period, before: st.Period | None, other: st.Snapshot | None, end: date, other_day: date) -> list[dict]:
    m, limit, issues = books.mapping, books.company.balance_tolerance, []
    f = st.figures(p.end, m)
    difference = sum(f.position.values(), ZERO) - f.profit_ytd
    if abs(difference) > limit:
        issues.append(_issue("st_unbalanced", "error", difference=money(difference)))
    if not books.has_profit(p.end.accounts):
        issues.append(_issue("st_no_profit"))
    if p.start is None:
        issues.append(_issue("st_no_start"))
    else:
        if p.start.closes_year and books.has_profit(p.start.accounts):
            issues.append(_issue("st_opening_profit", "info"))
        rows = {r["key"]: r["value"] for r in st.cash_flows(p, m) or []}
        if rows and abs(rows["cash_end"] - f.position.get("cash", ZERO)) > limit:
            issues.append(_issue("st_cash", "error", difference=money(rows["cash_end"] - f.position.get("cash", ZERO))))
        if p.movements is None:
            issues.append(_issue("st_no_movements", "info"))
    for x, day in ((p, end), (before, _year_back(end))):
        if x and x.start and abs(unexplained := st.unexplained_equity(x, m)) > limit:
            issues.append(
                _issue("st_unexplained", amount=money(unexplained), dividends=money(_dividend_credits(x, m)), day=str(day))
            )
    for x, day in ((p.end, end), (other, other_day)):
        for a, v in x.accounts.items() if x else ():
            if abs(v) > limit and is_suspense(books.accounts[a]):
                name = f"{books.accounts[a].code} {books.accounts[a].name_ar or books.accounts[a].name_en}"
                issues.append(_issue("st_suspense", name=name, balance=money(v), day=str(day)))
        amounts = st.figures(x, m).position if x else {}
        for code in _reversed_lines(amounts, limit):
            line = LINES[code]
            issues.append(
                _issue("st_reversed", name_ar=line.ar, name_en=line.en, balance=money(amounts[code]), day=str(day))
            )
        issues += _opposites(books, x, day, amounts) if x else []
    animals = {a: v for a, v in p.end.accounts.items() if v and m.get(a) == "inventory_cost" and _animal(books.accounts[a])}
    if animals:
        issues.append(_issue("st_animals", "info", count=len(animals), amount=money(sum(animals.values(), ZERO)), ids=list(animals)))
    if before is None:
        issues.append(_issue("st_no_comparative", "info"))
    if other is None:
        issues.append(_issue("st_no_comparative_position", "info"))
    for kind, control in partners.CONTROL_LINE.items():
        if not any(m.get(a) == control and v for a, v in p.end.accounts.items()):
            continue
        if (kind, end) not in books.partners:
            issues.append(_issue(f"st_no_{kind}"))
            continue
        if gap := books.partner_difference(kind, end, p.end.accounts):
            issues.append(_issue(f"st_gap_{kind}", difference=money(gap)))
        for name, balance, _ in books.partners[kind, end].lines:
            if books.is_opposite(kind, balance) and partners.is_tax_authority(name) and (kind, name) not in books.placements:
                issues.append(_issue("st_tax_partner", name=name, balance=money(balance)))
    if other:
        there = {e.kind for e in other.reclasses}
        if any(e.kind in partners.OPPOSITE and e.kind not in there for e in p.end.reclasses):
            issues.append(_issue("st_comparative_detail", "info"))
    return issues


def _animal(a: Account) -> bool:
    return is_animal(a.name_ar, a.group_name) or is_animal(a.name_en)


def _opposites(books: Books, s: st.Snapshot, day: date, amounts: dict[str, Decimal]) -> list[dict]:
    """Accounts whose balance is on the other side of the line they are in, and so reduces it without being seen."""
    limit, found, issues = books.company.balance_tolerance, {}, []
    reversed_ = _reversed_lines(amounts, limit)
    listed = {partners.CONTROL_LINE[k] for k, d in books.partners if d == day}  # shown by name instead
    for a, v in s.accounts.items():
        line, x = LINES[books.mapping[a]] if v else None, books.accounts[a]
        if line is None or line.block not in (*_ASSETS, *_LIABILITIES) or line.code in listed or line.code in reversed_ or is_suspense(x) or (x.is_contra and not line.contra):
            continue
        if (v < 0) == (line.block in _ASSETS and not line.contra):
            found.setdefault(line.code, []).append(abs(v))
    for code, values in found.items():
        shown = sum((-e.amount for e in books.entries if e.kind == "reclass" and e.amount < 0 and (e.from_line, e.as_of) == (code, day)), ZERO)
        left = sum(values, ZERO) - shown
        if left > limit:
            line = LINES[code]
            issues.append(_issue(
                "st_opposite", name_ar=line.ar, name_en=line.en, amount=money(left), count=len(values), day=str(day), from_line=code, to_line=OTHER_SIDE.get(code),
            ))  # fmt: skip
    for face in dict.fromkeys(LINES[c].face for c in amounts if LINES[c].block in _ASSETS):
        members = [c for c, x in LINES.items() if x.face == face]
        net = sum((amounts.get(c, ZERO) for c in members), ZERO)
        if len(members) > 1 and net < -limit and not {*members} & {*reversed_}:  # an allowance above what it is held against
            title = face_title(face)
            issues.append(_issue("st_reversed", name_ar=title[0], name_en=title[1], balance=money(net), day=str(day)))
    return issues


OWED_LINES = {
    "asset_payables": ("trade_payables", "accruals", "due_to_related", "other_current_liabilities", "other_non_current_liabilities"),
    "asset_receivables": ("receivables_gross", "prepayments", "due_from_related", "other_current_assets", "other_non_current_assets"),
    "interest_payables": ("accruals", "due_to_related", "other_current_liabilities", "other_non_current_liabilities"),
}  # fmt: skip


def _questions(books: Books, c: Columns, start: date, end: date) -> list[dict]:
    """What the statements need and balances cannot say, with the answers so far. An amount of None is not answered."""
    m, out = books.mapping, []
    any_on = lambda x, *lines: bool(x) and any(
        m.get(a) in lines for s in (x.end, x.start) if s for a, v in s.accounts.items() if v
    ) or bool(x and any(m.get(a) in lines and (d or k) for a, (d, k) in (x.movements or {}).items()))

    def ask(kind: str, column: int, days: list[tuple[date | None, date]], needed: bool, hint: Decimal | None = None) -> None:
        fields = []
        for starts, day in days:
            found = books.answer(kind, day, starts)
            total = books.flow_answers(kind, starts, day) if starts and not found else []
            fields.append({
                "starts": starts, "as_of": day, "line": found and found.from_line,
                "amount": money(found.amount) if found else money(sum((e.amount for e in total), ZERO)) if total else None,
            })  # fmt: skip
        out.append({
            "kind": kind, "column": column, "needed": needed and any(f["amount"] is None for f in fields), "fields": fields,
            "hint": None if hint is None else money(hint), "lines": [{"code": x, "ar": LINES[x].ar, "en": LINES[x].en} for x in OWED_LINES.get(kind, ())],
        })  # fmt: skip

    spans = ((0, c.now, start, end), (1, c.before, _year_back(start - DAY) + DAY, _year_back(end)))
    for n, x, first, last in spans:
        if x is None or x.start is None:
            continue
        cash = {r["key"]: r["value"] for r in st.cash_flows(x, m) or []}
        both = [(None, first - DAY), (None, last)]
        if any_on(x, "ppe_cost", "cwip", "intangibles_cost"):
            bought = cash.get("cf_capex", cash.get("cf_capex_net"))
            ask("asset_payables", n, both, bool(bought), bought and abs(bought))
            if sold := cash.get("cf_proceeds"):
                ask("asset_receivables", n, both, True, sold)
        if cost := (st.results(x, m) or {}).get("finance_cost_paid"):
            ask("interest_payables", n, both, False, abs(cost))
        if any_on(x, *st.DUE_KINDS["loans_due"]):
            credits = sum((k for a, (_, k) in (x.movements or {}).items() if m.get(a) in st.DUE_KINDS["loans_due"]), ZERO)
            ask("loans_received", n, [(first, last)], True, credits if x.movements else None)
            ask("asset_financed", n, [(first, last)], False)
    for n, s, day in ((0, c.now.end, end), (1, c.other, c.other_day)):
        for kind, lines in st.DUE_KINDS.items() if s else ():
            held = {x: -sum((v for a, v in s.accounts.items() if m.get(a) == x), ZERO) for x in lines}
            if any(held.values()):
                shown = st.figures(s, m).position
                ask(kind, n, [(None, day)], bool(held[lines[0]]) and not shown.get(lines[1]), sum(held.values(), ZERO))
    return out


def _unanswered(books: Books, c: Columns, questions: list[dict], end: date) -> list[dict]:
    """Questions still open, and answers the balances contradict. Nothing is assumed in their place."""
    m, limit = books.mapping, books.company.balance_tolerance
    issues = [_issue(f"st_ask_{q['kind']}", amount=q["hint"]) for q in questions if q["needed"] and q["column"] == 0]
    if any(q["needed"] and q["column"] == 1 for q in questions):
        issues.append(_issue("st_ask_comparative", "info"))
    for q in questions:
        for f in q["fields"]:
            if not f["amount"] or f["starts"]:
                continue
            day, due = f["as_of"], st.DUE_KINDS.get(q["kind"])
            shown = st.figures(books.snapshot(day), m).position
            held = abs(sum((shown.get(x, ZERO) for x in due or (f["line"],)), ZERO))
            if Decimal(f["amount"]) > held + limit:
                issues.append(_issue("st_over_due" if due else "st_over_line", amount=f["amount"], held=money(held), day=str(day)))
    for x, day in ((c.now, end), (c.before, _year_back(end))):
        cash = {r["key"]: r["value"] for r in (x and st.cash_flows(x, m)) or []}
        moved = cash.get("cf_investments", ZERO)
        if abs(moved) > limit and not any(e.kind == st.NON_CASH and "investments" == e.from_line for e in x.entries):
            issues.append(_issue("st_ask_non_cash", "info", amount=money(moved), day=str(day)))
        repaid = cash.get("cf_loans_repaid", ZERO)
        if repaid > limit:
            issues.append(_issue("st_loans_exceed", amount=money(repaid), day=str(day)))
    return issues


def _reversed_lines(amounts: dict[str, Decimal], limit: Decimal) -> list[str]:
    """Assets in credit and liabilities in debit, which belong on the other side unless they are allowances."""
    out = []
    for code, v in amounts.items():
        line = LINES.get(code)
        if line is None or line.contra or line.block not in (*_ASSETS, *_LIABILITIES):
            continue
        if (v < -limit) if line.block in _ASSETS else (v > limit):
            out.append(code)
    return out


def _dividend_credits(p: st.Period, mapping: dict[str, str]) -> Decimal:
    """What the dividends payable accounts were credited with: a hint for the user, never used in a figure."""
    return sum((c for a, (_, c) in (p.movements or {}).items() if mapping.get(a) == "dividends_payable"), ZERO)


def _details(books: Books, p: st.Period, before: st.Period | None, other: st.Snapshot | None) -> list[dict]:
    """The accounts behind every line, each with the row it came from."""
    out = []
    end_tb = next(t for t in books.tbs.values() if t.closing is p.end.accounts)
    zero = lambda s, a: None if s is None else s.accounts.get(a, ZERO)
    for a, line in books.mapping.items():
        flow = LINES[line].block == "profit_or_loss"
        now = p.end.accounts.get(a, ZERO)
        if flow:
            values = [st_flow(p, a), before and st_flow(before, a)]
        else:
            values = [now, zero(other, a)]
        at_start = zero(p.start, a)
        if not any(values) and not at_start and not now:
            continue
        x = books.accounts[a]
        out.append({
            "id": a, "code": x.code, "name_ar": x.name_ar, "name_en": x.name_en, "line": line,
            "values": [money(v) for v in values], "start": None if flow else money(at_start), "closing": money(now),
            "batch_id": str(end_tb.batch_id) if a in end_tb.rows else None, "source_row_id": end_tb.rows.get(a),
            "differs": differs(line, x.type, x.section),
        })  # fmt: skip
    return sorted(out, key=lambda x: x["code"])


def st_flow(p: st.Period, account: str) -> Decimal | None:
    """One income or expense account over the period, debit-positive like the ledger."""
    end = p.end.accounts.get(account, ZERO)
    if p.start_is_year_start:
        return end
    return None if p.start is None else end - p.start.accounts.get(account, ZERO)
