"""Deterministic validation of a list of customers or suppliers with their closing balances.

Only the closing balance is used: a system may leave partners without a balance out of its report, so the movements in
the file need not add up to those of the ledger. Balances are debit-positive.
"""

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

from .numbers import clean_text, fold, money, parse_amount
from .trial_balance import SourceRow, issue

FIELDS = ("partner", "balance", "balance_debit", "balance_credit")
CONTROL_LINE = {"customer_balances": "receivables_gross", "supplier_balances": "trade_payables"}
# Where a balance on the opposite side goes unless the user says otherwise, and the other places it can go
OPPOSITE = {
    "customer_balances": ("customer_advances", "accruals", "due_to_related", "other_current_liabilities"),
    "supplier_balances": ("supplier_advances_gross", "tax_receivable", "prepayments", "due_from_related", "other_current_assets"),
}
ZERO = Decimal(0)
# Whole phrases only: a company may well be called "Total Trading"
_TOTALS = {"total", "grand total", "الاجمالي", "اجمالي", "المجموع", "مجموع", "الاجمالي العام", "المجموع الكلي", "الاجمالي الكلي"}


@dataclass
class PartnerLine:
    row_no: int
    name: str
    balance: Decimal


def check_mapping(mapped: set[str]) -> str | None:
    if "partner" not in mapped:
        return "mapping_partner_required"
    pair = {"balance_debit", "balance_credit"} & mapped
    if len(pair) == 1:
        return "mapping_pair_incomplete"
    if pair and "balance" in mapped:
        return "mapping_pair_and_balance"
    return None if pair or "balance" in mapped else "mapping_balance_required"


def is_tax_authority(name: str) -> bool:
    text = f" {fold(name)} "
    return any(w in text for w in ("زكاه", "ضريبه", "zakat", "zatca", " vat ", "tax authority"))


def _balance(row: SourceRow, mapped: set[str], problems: list[dict]) -> Decimal:
    total = ZERO
    for f, sign in (("balance", 1), ("balance_debit", 1), ("balance_credit", -1)):
        if f in mapped:
            amount = parse_amount(row.values.get(f))
            if amount.error:
                problems.append(issue(amount.error, "error", f, value=row.values.get(f)))
            if amount.rounded:
                problems.append(issue("rounded", "warning", f, value=row.values.get(f)))
            total += sign * (amount.value or ZERO)
    return total


def validate(rows: list[SourceRow], mapped: set[str], customers: bool, tolerance: Decimal, control: Decimal | None):
    """`control` is the total in the trial balance. Returns (lines, row issues, batch issues, totals)."""
    lines: list[PartnerLine] = []
    row_issues: dict[int, list[dict]] = {}
    batch: list[dict] = []
    file_total: tuple[int, Decimal] | None = None
    for row in rows:
        name = clean_text(row.values.get("partner"))
        problems: list[dict] = []
        balance = _balance(row, mapped, problems)
        if fold(name) in _TOTALS:
            file_total = (row.row_no, balance)
            row_issues[row.row_no] = [issue("partner_total", "info")]
            continue
        if row.excluded:
            continue
        if not name and not balance and not problems:
            continue
        if not name:
            problems.append(issue("missing_name", "error", "partner"))
        if len(name) > 300:
            problems.append(issue("name_too_long", "error", "partner"))
        if balance and (balance > 0) != customers:
            problems.append(issue("partner_opposite", "info", None, balance=money(balance)))
        row_issues[row.row_no] = problems
        lines.append(PartnerLine(row.row_no, name, balance))
    counts = Counter(ln.name for ln in lines)
    for ln in lines:
        if ln.name and counts[ln.name] > 1:
            row_issues[ln.row_no].append(issue("partner_repeated", "warning", "partner", count=counts[ln.name]))
    if not lines:
        return lines, row_issues, [issue("no_rows", "error")], {}
    debit = sum((ln.balance for ln in lines if ln.balance > 0), ZERO)
    credit = -sum((ln.balance for ln in lines if ln.balance < 0), ZERO)
    net = debit - credit
    if file_total and abs(file_total[1] - net) > tolerance:
        batch.append(issue("partner_file_total", "warning", None, row=file_total[0], file=money(file_total[1]), total=money(net)))
    if control is None:
        batch.append(issue("partner_no_control", "warning"))
    elif abs(control - net) > tolerance:
        batch.append(issue("partner_mismatch", "warning", None, total=money(net), control=money(control), difference=money(net - control)))
    else:
        batch.append(issue("partner_match", "info", None, total=money(net)))
    return lines, row_issues, batch, {"closing": {"debit": money(debit), "credit": money(credit), "difference": money(net)}}
