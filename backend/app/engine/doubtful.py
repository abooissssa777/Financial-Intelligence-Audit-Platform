"""The allowance for doubtful debts from customer balances by days overdue: the provision matrix of IFRS 9 B5.5.35.

Rates are typed by a user, or worked out from past ageings by how much of each band stays unpaid and moves to the next.
None is ever assumed. Payments settle a customer's oldest amounts first, here and in the movement between two dates.
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

ZERO, CENT, HUNDRED = Decimal(0), Decimal("0.01"), Decimal(100)
RATE = Decimal("0.0001")  # percentages keep four places
MONTH = range(28, 32)


def round_(x: Decimal, to: Decimal = CENT) -> Decimal:
    return x.quantize(to, ROUND_HALF_UP)


def settled(amounts: list[Decimal]) -> list[Decimal]:
    """What a customer still owes in each band, once credits on the account are set against the oldest amounts."""
    credit = -sum((a for a in amounts if a < 0), ZERO)
    out = [max(a, ZERO) for a in amounts]
    for i in reversed(range(len(out))):
        used = min(out[i], credit)
        out[i], credit = out[i] - used, credit - used
    return out


@dataclass
class Exposure:
    bands: list[Decimal]  # customers in the matrix
    specific: dict[str, Decimal]  # customers with a rate of their own
    credits: Decimal  # customers who paid more than they owe, as a positive amount

    @property
    def total(self) -> Decimal:
        return sum(self.bands, ZERO) + sum(self.specific.values(), ZERO)


def exposure(lines: list[tuple[str, list[Decimal]]], count: int, named: set[str] = frozenset()) -> Exposure:
    out = Exposure([ZERO] * count, {}, ZERO)
    for name, amounts in lines:
        balance = sum(amounts, ZERO)
        if balance <= 0:
            out.credits -= balance
        elif name in named:
            out.specific[name] = out.specific.get(name, ZERO) + balance
        else:
            out.bands = [a + b for a, b in zip(out.bands, settled(amounts), strict=True)]
    return out


# ---- rates from past ageings


@dataclass
class Table:
    """One past ageing: what each customer owed in each band."""

    day: date
    customers: dict[str, list[Decimal]]

    @classmethod
    def of(cls, day: date, lines: list[tuple[str, list[Decimal]]]) -> "Table":
        found: dict[str, list[Decimal]] = {}
        for name, amounts in lines:
            found[name] = [a + b for a, b in zip(found[name], amounts, strict=True)] if name in found else amounts
        return cls(day, {n: settled(a) for n, a in found.items() if sum(a, ZERO) > 0})


@dataclass
class Roll:
    """The step from one band to the next over all the months: what was there, and what of it was still unpaid."""

    owed: Decimal
    moved: Decimal

    @property
    def rate(self) -> Decimal | None:
        return round_(self.moved * HUNDRED / self.owed, RATE) if self.owed else None


def monthly(bands: list[dict]) -> bool:
    """Each band but the last covers a month, so what is unpaid a month later stands in the next one."""
    return all(b["first"] is None or b["last"] - b["first"] + 1 in MONTH for b in bands[:-1])


def months(tables: list[Table]) -> list[tuple[Table, Table]]:
    """Each table with the one of the following month."""
    at = {(t.day.year * 12 + t.day.month): t for t in tables}
    return [(t, at[m + 1]) for m, t in sorted(at.items()) if m + 1 in at]


def rolls(pairs: list[tuple[Table, Table]], count: int) -> list[Roll]:
    """For every customer, no more can have moved than was owed, nor than now stands in the next band."""
    out = [Roll(ZERO, ZERO) for _ in range(count - 1)]
    for a, b in pairs:
        for name, was in a.customers.items():
            now = b.customers.get(name, [ZERO] * count)
            for i, r in enumerate(out):
                r.owed += was[i]
                r.moved += min(was[i], now[i + 1])
    return out


def loss_rates(steps: list[Roll], after_default: Decimal, forward: Decimal) -> list[Decimal | None]:
    """The percentage of each band expected to be lost: the chance of reaching the last band, times the loss there.

    `forward` adjusts for the conditions ahead, in percent: 10 raises every rate by a tenth. No rate passes 100%.
    """
    out: list[Decimal | None] = []
    chance: Decimal | None = Decimal(1)
    raised = after_default * (1 + forward / HUNDRED)
    for step in [None, *reversed(steps)]:
        if step is not None:
            chance = None if chance is None or not step.owed else chance * step.moved / step.owed
        out.append(None if chance is None else round_(min(max(chance * raised, ZERO), HUNDRED), RATE))
    return out[::-1]


def allowance(owed: Decimal, rate: Decimal) -> Decimal:
    return round_(owed * rate / HUNDRED)
