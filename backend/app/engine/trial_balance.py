"""Deterministic trial balance normalisation and validation.

Pure functions: no database, no network, no AI. The same input always gives the same result.
Convention: a signed balance is debit-positive.
"""

import re
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from .numbers import clean_text, money, parse_amount

ZERO = Decimal(0)
GROUPS = ("opening", "movement", "closing")
AMOUNT_FIELDS = (
    "opening_debit", "opening_credit", "opening_balance",
    "movement_debit", "movement_credit",
    "closing_debit", "closing_credit", "closing_balance",
)  # fmt: skip
FIELDS = ("code", "name", *AMOUNT_FIELDS)
DEBIT_NORMAL = {"asset", "expense"}
# Rows that repeat other rows. They must be excluded, by a user, before posting.
STRUCTURAL = ("total_row", "label_row", "summary_account")

_TOTAL = re.compile(r"^(grand\s+|sub\s*-?)?totals?\b|^(ال)?[إا]جمالي|^(ال)?مجموع", re.IGNORECASE)

Pair = tuple[Decimal, Decimal]


@dataclass
class SourceRow:
    row_no: int
    values: dict[str, str]  # mapped field -> text, corrections already applied
    raw: list[str] = field(default_factory=list)
    excluded: bool = False


@dataclass
class Line:
    row_no: int
    code: str
    name: str
    opening: Pair | None
    movement: Pair | None
    closing: Pair
    closing_derived: bool


@dataclass
class Context:
    mapped: set[str]
    tolerance: Decimal
    accounts: dict[str, str | None] = field(default_factory=dict)  # code -> type
    group_codes: set[str] = field(default_factory=set)  # accounts that have children
    contra_codes: set[str] = field(default_factory=set)  # accounts that normally sit on the opposite side
    inactive_codes: set[str] = field(default_factory=set)
    create_missing: bool = False
    previous_closing: dict[str, Decimal] | None = None  # comparable prior balances, net


@dataclass
class Result:
    lines: list[Line]
    row_issues: dict[int, list[dict]]
    issues: list[dict]
    totals: dict[str, dict[str, str]]

    @property
    def error_count(self) -> int:
        every = self.issues + [i for row in self.row_issues.values() for i in row]
        return sum(i["severity"] == "error" for i in every)


def issue(code: str, severity: str, field_: str | None = None, **params) -> dict:
    return {"code": code, "severity": severity, "field": field_, "params": params}


def check_mapping(mapped: set[str]) -> str | None:
    """Return an error code when the mapped columns cannot give a closing balance."""
    if "code" not in mapped:
        return "mapping_code_required"
    for group in GROUPS:
        sides = {f"{group}_debit", f"{group}_credit"} & mapped
        if len(sides) == 1:
            return "mapping_pair_incomplete"
        if sides and f"{group}_balance" in mapped:
            return "mapping_pair_and_balance"
    has = {g: any(f.startswith(g) for f in mapped) for g in GROUPS}
    if not has["closing"] and not (has["opening"] and has["movement"]):
        return "mapping_closing_required"
    return None


def split(net: Decimal) -> Pair:
    return (net, ZERO) if net >= 0 else (ZERO, -net)


def net(pair: Pair) -> Decimal:
    return pair[0] - pair[1]


def _amounts(row: SourceRow, mapped: set[str], issues: list[dict]) -> dict[str, Pair | None]:
    parsed: dict[str, Decimal] = {}
    for f in AMOUNT_FIELDS:
        if f not in mapped:
            continue
        amount = parse_amount(row.values.get(f))
        if amount.error:
            issues.append(issue(amount.error, "error", f, value=row.values.get(f)))
        if amount.rounded:
            issues.append(issue("rounded", "warning", f, value=row.values.get(f)))
        parsed[f] = amount.value or ZERO
        if parsed[f] < 0 and not f.endswith("_balance"):
            issues.append(issue("negative_amount", "warning", f, value=money(parsed[f])))
    out: dict[str, Pair | None] = {}
    for g in GROUPS:
        if f"{g}_balance" in parsed:
            out[g] = split(parsed[f"{g}_balance"])
        elif f"{g}_debit" in parsed:
            out[g] = (parsed[f"{g}_debit"], parsed[f"{g}_credit"])
        else:
            out[g] = None
    return out


def _structure(row: SourceRow, code: str, amounts: dict[str, Pair | None]) -> str | None:
    texts = [clean_text(c) for c in (row.raw or row.values.values())]
    if any(_TOTAL.match(t) for t in texts) and not re.search(r"\d", code):
        return "total_row"
    if not code and all(p is None or p == (ZERO, ZERO) for p in amounts.values()):
        return "label_row"
    return None


def _summary_codes(lines: list[Line]) -> set[str]:
    """Codes whose closing net equals the sum of the more detailed codes that start with them."""
    nets = {ln.code: net(ln.closing) for ln in lines}
    codes = sorted(nets)
    running, sums = ZERO, [ZERO]
    is_parent = [i + 1 < len(codes) and codes[i + 1].startswith(c) for i, c in enumerate(codes)]
    for i, c in enumerate(codes):
        running += ZERO if is_parent[i] else nets[c]
        sums.append(running)
    found = set()
    for i, c in enumerate(codes):
        if is_parent[i]:
            end = bisect_left(codes, c + "\U0010ffff")
            if nets[c] != 0 and sums[end] - sums[i + 1] == nets[c]:
                found.add(c)
    return found


def validate(rows: list[SourceRow], ctx: Context) -> Result:
    row_issues: dict[int, list[dict]] = defaultdict(list)
    batch: list[dict] = []
    lines: list[Line] = []
    last_total: tuple[int, dict[str, Pair | None]] | None = None

    for row in rows:
        problems: list[dict] = []
        code = clean_text(row.values.get("code"))
        name = clean_text(row.values.get("name"))
        amounts = _amounts(row, ctx.mapped, problems)
        structure = _structure(row, code, amounts)
        if structure == "total_row" and not any(p["severity"] == "error" for p in problems):
            last_total = (row.row_no, amounts)
        if row.excluded:
            continue
        if structure:
            row_issues[row.row_no] = [issue(structure, "error")]
            continue
        if not code:
            problems.append(issue("missing_code", "error", "code"))
        elif len(code) > 50:
            problems.append(issue("code_too_long", "error", "code"))
        if len(name) > 300:
            problems.append(issue("name_too_long", "error", "name"))
        opening, movement, closing = (amounts[g] for g in GROUPS)
        derived = closing is None
        if derived:
            closing = split(net(opening) + net(movement))
        elif opening is not None and movement is not None:
            expected = net(opening) + net(movement)
            if abs(expected - net(closing)) > ctx.tolerance:
                problems.append(
                    issue("roll_forward", "error", None, expected=money(expected), actual=money(net(closing)))
                )
        if closing[0] and closing[1]:
            problems.append(issue("both_sides", "warning", "closing_debit"))
        if code:
            if code in ctx.accounts:
                kind = ctx.accounts[code]
                balance = net(closing)
                if kind and balance and (balance > 0) != ((kind in DEBIT_NORMAL) != (code in ctx.contra_codes)):
                    problems.append(
                        issue("unexpected_side", "warning", None, type=kind, balance=money(balance))
                    )
                if code in ctx.inactive_codes:
                    problems.append(issue("inactive_account", "warning", "code"))
            elif not ctx.create_missing:
                problems.append(issue("unknown_account", "error", "code"))
            else:
                problems.append(issue("new_account", "warning", "code"))
                if not name:
                    problems.append(issue("missing_name", "error", "name"))
        row_issues[row.row_no] = problems
        lines.append(Line(row.row_no, code, name, opening, movement, closing, derived))

    counts = Counter(ln.code for ln in lines if ln.code)
    unique = [ln for ln in lines if ln.code and counts[ln.code] == 1]
    summary = _summary_codes(unique) | (ctx.group_codes & counts.keys())
    for ln in lines:
        if counts.get(ln.code, 0) > 1:
            row_issues[ln.row_no].append(issue("duplicate_code", "error", "code", count=counts[ln.code]))
        if ln.code in summary:
            row_issues[ln.row_no].append(issue("summary_account", "error", "code"))

    totals: dict[str, dict[str, str]] = {}
    sums: dict[str, Pair] = {}
    if not lines:
        batch.append(issue("no_rows", "error"))
    for g in GROUPS:
        pairs = [getattr(ln, g) for ln in lines]
        if not pairs or any(p is None for p in pairs):
            continue
        debit, credit = sum((p[0] for p in pairs), ZERO), sum((p[1] for p in pairs), ZERO)
        diff = debit - credit
        sums[g] = (debit, credit)
        totals[g] = {"debit": money(debit), "credit": money(credit), "difference": money(diff)}
        if abs(diff) > ctx.tolerance:
            batch.append(issue("unbalanced", "error", g, difference=money(diff)))
        elif diff:
            batch.append(issue("within_tolerance", "warning", g, difference=money(diff)))

    if last_total:
        row_no, amounts = last_total
        for g, pair in amounts.items():
            if pair and g in sums and f"{g}_balance" not in ctx.mapped and pair != sums[g]:
                batch.append(
                    issue(
                        "control_total", "warning", g, row=row_no,
                        file_debit=money(pair[0]), file_credit=money(pair[1]),
                        debit=money(sums[g][0]), credit=money(sums[g][1]),
                    )  # fmt: skip
                )

    if ctx.previous_closing is not None and "opening" in sums:
        opening = {ln.code: net(ln.opening) for ln in unique if ln.opening is not None}
        by_code = {ln.code: ln.row_no for ln in unique}
        for code, before in ctx.previous_closing.items():
            now = opening.get(code)
            if now is None and before:
                batch.append(issue("account_disappeared", "warning", None, account=code, previous=money(before)))
            elif now is not None and abs(now - before) > ctx.tolerance:
                row_issues[by_code[code]].append(
                    issue("opening_mismatch", "warning", None, previous=money(before), opening=money(now))
                )
    return Result(lines, dict(row_issues), batch, totals)
