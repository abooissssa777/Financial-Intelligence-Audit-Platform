"""Exact parsing of amounts as they appear in accounting files. No floats, no guessing."""

import re
from dataclasses import dataclass
from decimal import Decimal

SCALE = Decimal("0.0001")
LIMIT = Decimal(10) ** 15

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_CURRENCY = re.compile(r"^(?:SAR|SR|ر\.?\s?س\.?|ريال|﷼|\u20c1)\s*|\s*(?:SAR|SR|ر\.?\s?س\.?|ريال|﷼|\u20c1)$", re.IGNORECASE)
_NUMBER = re.compile(r"(?:\d+|\d{1,3}(?:,\d{3})+)?(?:\.\d+)?")
_INVISIBLE = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")

_MARKS = re.compile("[\u064b-\u0652\u0640]")
_LETTERS = str.maketrans("أإآةى", "اااهي")


@dataclass(frozen=True)
class Amount:
    value: Decimal | None  # None when the cell is blank or unreadable
    error: str | None = None  # "invalid_number"
    rounded: bool = False


def clean_text(raw: str | None) -> str:
    return " ".join(_INVISIBLE.sub("", raw or "").replace("\u00a0", " ").split())


def fold(text: str | None) -> str:
    """Wording reduced to what matters when comparing: no marks, one form of each letter, no punctuation."""
    s = _MARKS.sub("", clean_text(text)).lower().translate(_LETTERS)
    return " ".join(re.sub(r"[_\-–—/.,&()\[\]*'’:]+", " ", s).split())


def parse_amount(raw: str | None) -> Amount:
    """Accepts Arabic or Latin digits, thousands separators, (negatives), trailing minus, SAR marks.

    A number whose separators are ambiguous, such as "1.234,56", is reported, never interpreted.
    """
    s = clean_text(raw).translate(_DIGITS)
    if not s:
        return Amount(None)
    if s in {"-", "–", "—"}:  # accounting format for zero
        return Amount(Decimal(0))
    s = s.replace("٬", ",").replace("٫", ".").replace("−", "-").replace("–", "-")
    s = _CURRENCY.sub("", s).strip()
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1].strip()
        s = _CURRENCY.sub("", s).strip()
    elif s.startswith("-") or s.endswith("-"):
        negative = True
        s = (s[1:] if s.startswith("-") else s[:-1]).strip()
    elif s.startswith("+"):
        s = s[1:]
    s = _CURRENCY.sub("", s).strip()
    if not s or not _NUMBER.fullmatch(s):
        return Amount(None, "invalid_number")
    value = Decimal(s.replace(",", ""))
    if value >= LIMIT:
        return Amount(None, "invalid_number")
    stored = value.quantize(SCALE)
    return Amount(-stored if negative else stored, rounded=stored != value)


def money(value: Decimal | None) -> str | None:
    """Plain decimal string for JSON: at least 2 places, up to 4."""
    if value is None:
        return None
    s = format(value.quantize(SCALE), "f")
    return s.removesuffix("00")
