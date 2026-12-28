"""The zakat base and the zakat due for a financial year, under the Saudi regulation for zakat collection.

Ministerial Resolution 1007 of 19/08/1445H, for financial years that start from 1 January 2024. The articles are named
beside each step. Pure functions: the amounts come from the books, and what each one is treated as comes from a user.
A treatment is only ever proposed here, and nothing is calculated before the user has confirmed all of them.
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

ZERO, CENT = Decimal(0), Decimal("0.01")
RATE, HIJRI_DAYS = Decimal("0.025"), 354  # Article 15

# What an amount can be treated as
DEDUCT, KEEP = "deduct", "keep"  # an asset taken out of the base, or left in it
EQUITY, LONG, CURRENT = "equity", "long", "current"  # added in full; added up to what is deducted; not added by itself


@dataclass(frozen=True)
class Rule:
    options: tuple[str, ...]
    proposed: str | None  # None: the books cannot say, so nothing is proposed
    article: str


_FIXED = Rule((DEDUCT, KEEP), DEDUCT, "26")
_KEPT = Rule((KEEP, DEDUCT), KEEP, "26")
_OWED = Rule((CURRENT, LONG, EQUITY), CURRENT, "29")
_LOAN = Rule((LONG, EQUITY), LONG, "29")
_OWN = Rule((EQUITY,), EQUITY, "23")
_PROVISION = Rule((EQUITY,), EQUITY, "24")

# Rows of the financial position, by the row or the line they are shown on
RULES = {
    "ppe": _FIXED, "cwip": _FIXED, "rou": _FIXED, "intangibles": Rule((DEDUCT, KEEP), DEDUCT, "50"), "biological_non_current": Rule((DEDUCT, KEEP), DEDUCT, "51"),
    "investments": Rule((DEDUCT, KEEP), None, "43"), "other_non_current_assets": Rule((DEDUCT, KEEP), None, "26"),
    "inventory": Rule((KEEP, DEDUCT), KEEP, "52"), "biological_current": _KEPT, "receivables": _KEPT, "due_from_related": Rule((KEEP, DEDUCT), None, "31"),
    "prepayments": _KEPT, "supplier_advances": _KEPT, "tax_receivable": _KEPT, "other_current_assets": _KEPT, "cash": _KEPT,
    "inventory_allowance": _PROVISION, "receivables_allowance": _PROVISION, "supplier_advances_allowance": _PROVISION,
    "capital": _OWN, "statutory_reserve": _OWN, "other_reserves": _OWN, "other_comprehensive_reserve": _OWN, "retained_earnings": _OWN, "profit": _OWN,
    "partners_current": Rule((EQUITY, LONG, CURRENT), None, "30"),
    "loans_non_current": _LOAN, "lease_non_current": Rule((LONG,), LONG, "29"), "end_of_service": Rule((LONG,), LONG, "24"),
    "other_non_current_liabilities": Rule((LONG, EQUITY), None, "29"),
    "trade_payables": _OWED, "accruals": _OWED, "customer_advances": _OWED, "due_to_related": Rule((CURRENT, LONG, EQUITY), None, "30"),
    "loans_current": _OWED, "lease_current": Rule((CURRENT, LONG), CURRENT, "29"), "dividends_payable": Rule((EQUITY,), EQUITY, "36"),
    "vat_payable": Rule((CURRENT,), CURRENT, "29"), "zakat_payable": Rule((EQUITY, CURRENT), EQUITY, "24"), "provisions": _PROVISION, "other_current_liabilities": _OWED,
}  # fmt: skip
PARTNER_DEBIT = Rule((EQUITY, KEEP), None, "31")  # partners who owe the company: taken off equity, or an asset left in the base
ALLOWANCES = ("inventory_allowance", "receivables_allowance", "supplier_advances_allowance")


def rule(key: str, amount: Decimal) -> Rule:
    return PARTNER_DEBIT if key == "partners_current" and amount < 0 else RULES[key]


@dataclass(frozen=True)
class Item:
    """One row of the financial position. `amount` is positive the usual way round: assets in debit, the rest in credit."""

    key: str
    block: str  # non_current_assets, current_assets, equity, non_current_liabilities, current_liabilities, allowance
    amount: Decimal
    treatment: str
    part: Decimal | None = None  # the treatment covers only this much, and the rest stays what it is by nature


NATURE = {
    "non_current_assets": KEEP, "current_assets": KEEP, "equity": EQUITY, "allowance": EQUITY, "non_current_liabilities": LONG,
    "current_liabilities": CURRENT,
}  # fmt: skip


def split(item: Item) -> dict[str, Decimal]:
    """The amount by treatment."""
    nature = NATURE[item.block]
    if item.part is None or item.treatment == nature:
        return {item.treatment: item.amount}
    return {item.treatment: item.part, nature: item.amount - item.part}


@dataclass
class Result:
    equity: Decimal = ZERO  # Articles 23(1), 24, 30, 36, 39
    long: Decimal = ZERO
    current: Decimal = ZERO
    non_current_assets: Decimal = ZERO
    current_assets: Decimal = ZERO
    deducted_non_current: Decimal = ZERO
    deducted_current: Decimal = ZERO
    book_profit: Decimal = ZERO
    adjustments: Decimal = ZERO
    days: int = 0
    saudi_share: Decimal = Decimal(100)
    # worked out below
    excluded: Decimal = ZERO  # Article 25(2)
    current_added: Decimal = ZERO  # Article 25(3)
    current_excess: Decimal = ZERO  # Article 29: current liabilities above current assets
    liabilities: Decimal = ZERO  # Article 25(4)
    base: Decimal = ZERO  # Articles 23 and 26, before the limits
    minimum: Decimal | None = None  # Article 27, when it applies
    maximum: Decimal = ZERO  # Article 28
    limit: str | None = None  # "minimum", "maximum" or "none": there is no base
    conflict: bool = False  # the minimum is above the maximum
    final: Decimal = ZERO
    saudi_base: Decimal = ZERO
    zakat: Decimal = ZERO
    parts: dict[str, dict[str, Decimal]] = field(default_factory=dict)

    @property
    def deducted(self) -> Decimal:
        return self.deducted_non_current + self.deducted_current

    @property
    def adjusted_profit(self) -> Decimal:
        return self.book_profit + self.adjustments

    @property
    def undeducted(self) -> Decimal:
        return self.non_current_assets + self.current_assets - self.deducted


def round_(x: Decimal) -> Decimal:
    return x.quantize(CENT, ROUND_HALF_UP)


def calculate(items: list[Item], book_profit: Decimal, adjustments: Decimal, days: int, saudi_share: Decimal = Decimal(100)) -> Result:
    """`adjustments` is adjusted less book net profit, so expenses that are not accepted are positive."""
    r = Result(book_profit=book_profit, adjustments=adjustments, days=days, saudi_share=saudi_share)
    for x in items:
        r.parts[x.key] = split(x)
        for treatment, amount in r.parts[x.key].items():
            if x.block in ("non_current_assets", "current_assets"):
                setattr(r, x.block, getattr(r, x.block) + amount)
                if treatment == DEDUCT:
                    side = "deducted_non_current" if x.block == "non_current_assets" else "deducted_current"
                    setattr(r, side, getattr(r, side) + amount)
            elif treatment == KEEP:  # partners who owe the company, left in the base as an asset
                r.current_assets -= amount
            else:
                setattr(r, treatment, getattr(r, treatment) + amount)

    kept = r.non_current_assets - r.deducted_non_current
    if r.non_current_assets > 0 and kept > 0 and r.long > 0:
        r.excluded = round_(min(kept * r.long / r.non_current_assets, kept))
    if r.current_assets > 0 and r.deducted_current > 0 and r.current > 0:
        r.current_added = round_(min(r.deducted_current * r.current / r.current_assets, r.deducted_current))
    r.current_excess = max(r.current - r.current_assets, ZERO)
    r.liabilities = max(min(r.long - r.excluded + r.current_added + r.current_excess, r.deducted), ZERO)
    r.base = r.equity + r.liabilities + r.adjustments - r.deducted
    r.maximum = r.equity + r.adjustments

    r.final = r.base
    if r.adjusted_profit > 0 and r.base < r.adjusted_profit:
        r.minimum = min(r.undeducted + r.adjustments, r.adjusted_profit)
        if r.minimum > r.base:
            r.final, r.limit = r.minimum, "minimum"
    if r.final > r.maximum:
        r.conflict, r.final, r.limit = r.limit == "minimum", r.maximum, "maximum"
    if r.final <= 0:
        r.final, r.limit = ZERO, "none"
    r.saudi_base = round_(r.final * saudi_share / 100)
    r.zakat = round_(r.saudi_base * RATE * days / HIJRI_DAYS)
    return r
