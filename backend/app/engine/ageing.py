"""Deterministic validation of customer balances spread over the days they are overdue.

The bands come from the titles of the file ("1-30", "أكثر من 120"), so any system's own bands can be read. A title that
does not say its days is refused, never interpreted.
"""

import re
from dataclasses import dataclass, replace
from decimal import Decimal

from . import partners
from .numbers import _DIGITS, clean_text, fold, money, parse_amount
from .trial_balance import SourceRow, issue

BANDS = tuple(f"band{n}" for n in range(1, 11))
FIELDS = ("partner", "not_due", *BANDS, "total")
CONTROL_LINE = "receivables_gross"
ZERO = Decimal(0)
_NOT_DUE = {
    "at date", "as of date", "not due", "not yet due", "current", "undue", "غير مستحق", "غير مستحقه", "لم يستحق", "لم يحن", "لم يحن موعده",
    "في التاريخ", "في تاريخ", "حتي تاريخه", "غير متاخر", "غير متاخره",
}  # fmt: skip
_OPEN = ("اكثر", "اقدم", "فوق", "older", "over", "above", "more", ">", "+")
_TOTAL = {"total", "balance", "الاجمالي", "اجمالي", "المجموع", "مجموع", "الرصيد", "total due", "اجمالي الرصيد"}


@dataclass(frozen=True)
class Band:
    label: str
    first: int | None  # days overdue; None for what is not due yet, and for "older" without a number
    last: int | None  # None when it has no end


@dataclass
class AgeingLine:
    row_no: int
    name: str
    balance: Decimal
    amounts: list[Decimal]


def read_title(title: str) -> str | Band | None:
    """What a column holds by its title: "not_due", "total", a band, or None."""
    text = fold(title)
    if text in _NOT_DUE:
        return "not_due"
    if text in _TOTAL:
        return "total"
    raw = clean_text(title).translate(_DIGITS)
    if re.search(r"\d[/.]\d|\d{4}", raw):  # a date
        return None
    days = [int(x) for x in re.findall(r"\d+", raw)]
    is_open = any(x in raw.lower() or x in text for x in _OPEN)
    if len(days) == 2 and not is_open:
        return Band(clean_text(title), *sorted(days))
    if len(days) <= 1 and is_open:
        return Band(clean_text(title), days[0] + 1 if days else None, None)
    return None


def bands_of(mapping: dict[str, int], titles: list[str]) -> list[dict] | None:
    """The mapped bands from the least overdue to the most, or None when their titles do not make a sequence."""
    found: list[tuple[str, Band]] = []
    for f in (f for f in BANDS if f in mapping):
        if not isinstance(band := read_title(titles[mapping[f]]), Band):
            return None
        found.append((f, band))
    found.sort(key=lambda x: (x[1].last is None, x[1].first or 0))
    at = None
    out = []
    for f, b in found:
        first = b.first if b.first is not None else at
        # "120+", "121+" and "more than 120" are one band, "30-60" may follow "0-30", and the first may start at 0
        if first is None or (at is not None and first not in (at - 1, at, at + 1)) or (at is None and first > 1):
            return None
        first = max(1, at or 0)
        if b.last is not None and b.last < first:
            return None
        out.append({"field": f, "label": b.label, "first": first, "last": b.last})
        at = b.last + 1 if b.last is not None else None
        if at is None and f != found[-1][0]:
            return None
    if "not_due" in mapping:
        out.insert(0, {"field": "not_due", "label": clean_text(titles[mapping["not_due"]]), "first": None, "last": None})
    return out


def check_mapping(mapped: set[str]) -> str | None:
    if "partner" not in mapped:
        return "mapping_partner_required"
    return None if mapped & set(BANDS) else "mapping_bands_required"


def validate(rows: list[SourceRow], mapped: set[str], bands: list[dict], tolerance: Decimal, control: Decimal | None):
    """As for any list of customers, and every balance must be the sum of its bands."""
    amounts: dict[int, list[Decimal]] = {}
    problems: dict[int, list[dict]] = {}
    simple = []
    for row in rows:
        found: list[dict] = []
        values = []
        for b in bands:
            a = parse_amount(row.values.get(b["field"]))
            if a.error:
                found.append(issue(a.error, "error", b["field"], value=row.values.get(b["field"])))
            values.append(a.value or ZERO)
        total = sum(values, ZERO)
        if "total" in mapped:
            a = parse_amount(row.values.get("total"))
            if a.error:
                found.append(issue(a.error, "error", "total", value=row.values.get("total")))
            elif a.value is not None and abs(a.value - total) > tolerance:
                found.append(issue("ageing_row_total", "error", "total", total=money(a.value), bands=money(total)))
        amounts[row.row_no], problems[row.row_no] = values, found
        blank = total == 0 and not any(values)
        simple.append(replace(row, values={"partner": row.values.get("partner"), "balance": "" if blank else str(total)}))
    lines, row_issues, batch, totals = partners.validate(simple, {"partner", "balance"}, True, tolerance, control)
    counted = {ln.row_no for ln in lines}
    for n in counted:
        row_issues[n] = [*problems[n], *row_issues[n]]
    return [AgeingLine(ln.row_no, ln.name, ln.balance, amounts[ln.row_no]) for ln in lines], row_issues, batch, totals
