"""Suggest which column holds what. A suggestion only: the user confirms every mapping."""

import re

from ..engine.numbers import clean_text
from ..models import ImportKind

_FOLD = str.maketrans("أإآةى", "اااهي")
_GROUP = {
    "opening": ("افتتاح", "اول المده", "سابق", "opening", "beginning", "initial"),
    "closing": ("ختام", "اخر المده", "نهائي", "closing", "ending", "الرصيد", "رصيد", "balance"),
    "movement": ("حركه", "حركات", "مجاميع", "movement", "transaction", "activity"),
}
_SIDE = {"debit": ("مدين", "debit"), "credit": ("دائن", "credit")}
_CODE = ("رقم الحساب", "كود", "رمز", "account code", "account no", "account number", "gl account", "code")
_CHART = [
    ("parent_code", ("parent", "الحساب الاب", "الرئيسي", "الحساب الاعلي")),
    ("type", ("type", "نوع", "تصنيف", "classification")),
    ("name_en", ("english", "انجليزي", "name en")),
    ("code", _CODE),
    ("name_ar", ("arabic", "عربي", "اسم", "name")),
]


def _norm(text: str) -> str:
    text = re.sub("[\u064b-\u0652\u0640]", "", clean_text(text)).lower().translate(_FOLD)
    return " ".join(re.sub(r"[_\-/.]+", " ", text).split())


def _has(text: str, terms) -> bool:
    return any(t in text for t in terms)


def headers(rows: list[list[str]], header_row: int, header_rows: int) -> list[str]:
    """Column titles. In a two-row header the upper title spans the blank cells to its right."""
    top = [clean_text(c) for c in rows[header_row - 1]]
    if header_rows == 1 or header_row >= len(rows):
        return top
    bottom = [clean_text(c) for c in rows[header_row]]
    out, group = [], ""
    for t, b in zip(top, bottom, strict=True):
        group = t or (group if b else "")
        out.append(" / ".join(dict.fromkeys(x for x in (group, b) if x)))
    return out


def _side(title: str) -> str | None:
    for side, terms in _SIDE.items():
        if _has(title, terms) or re.search(rf"\b{side[0]}r\b", title):
            return side
    return None


def find_header(rows: list[list[str]]) -> tuple[int, int]:
    """Best guess at (1-based header row, number of header rows)."""

    def score(row: list[str]) -> int:
        cells = [_norm(c) for c in row if c.strip() and not re.search(r"\d", c) and len(c) < 60]
        words = (*_CODE, "اسم", "name", "نوع", "type", *_SIDE["debit"], *_SIDE["credit"], *_GROUP["closing"], *_GROUP["opening"], *_GROUP["movement"])  # fmt: skip
        return sum(_has(c, words) for c in cells) if len(cells) > 1 else 0

    scores = [score(r) for r in rows[:30]]
    if not any(scores):
        return 1, 1
    best = scores.index(max(scores))

    def sides(i: int) -> int:
        return sum(bool(_side(_norm(c))) for c in rows[i]) if 0 <= i < len(rows) else 0

    if best > 0 and scores[best - 1] and sides(best) >= 2 and not sides(best - 1):
        return best, 2
    if sides(best) == 0 and sides(best + 1) >= 2:
        return best + 1, 2
    return best + 1, 1


def suggest(kind: str, titles: list[str]) -> tuple[dict[str, int], list[str]]:
    """Return (field -> column, fields whose meaning the header leaves open)."""
    names = [_norm(t) for t in titles]
    found: dict[str, int] = {}
    if kind == ImportKind.chart_of_accounts:
        for i, n in enumerate(names):
            for f, terms in _CHART:
                if n and _has(n, terms):
                    found.setdefault(f, i)
                    break
        return found, []

    unclear: list[int] = []
    for i, n in enumerate(names):
        side = _side(n)
        group = next((g for g, terms in _GROUP.items() if _has(n, terms)), None)
        if side and group:
            found.setdefault(f"{group}_{side}", i)
        elif side:
            unclear.append(i)
        elif group in ("opening", "closing"):
            found.setdefault(f"{group}_balance", i)
        elif _has(n, _CODE) or n == "رقم":
            found.setdefault("code", i)
        elif _has(n, ("اسم", "name", "description", "البيان", "الحساب")):
            found.setdefault("name", i)
    if "account" in names:  # the code when nothing else is, otherwise the name
        found.setdefault("name" if "code" in found else "code", names.index("account"))
    for g in ("opening", "closing"):
        if f"{g}_debit" in found or f"{g}_credit" in found:
            found.pop(f"{g}_balance", None)
    # Bare "Debit / Credit" columns are movements when the file also has balances, otherwise the balance itself.
    group = "movement" if any(f.startswith(("opening", "closing")) for f in found) else "closing"
    ambiguous = []
    for i in unclear:
        f = f"{group}_{_side(names[i])}"
        if f not in found:
            found[f] = i
            ambiguous.append(f)
    return found, ambiguous
