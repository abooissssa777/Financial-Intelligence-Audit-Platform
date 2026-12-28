"""Suggest which column holds what. A suggestion only: the user confirms every mapping."""

import re

from ..engine import ageing, classes
from ..engine.chart import is_arabic, split_code_name
from ..engine.numbers import clean_text, fold
from ..models import PARTNER_KINDS, ImportKind

_GROUP = {
    "opening": ("افتتاح", "اول المده", "سابق", "opening", "beginning", "initial"),
    "closing": ("ختام", "اخر المده", "نهائي", "closing", "ending", "الرصيد", "رصيد", "balance"),
    "movement": ("حركه", "حركات", "مجاميع", "movement", "transaction", "activity"),
}
_BARE = {"balance", "رصيد", "الرصيد"}
_SIDE = {"debit": ("مدين", "debit"), "credit": ("دائن", "credit")}
_CODE = ("رقم الحساب", "كود", "رمز", "account code", "account no", "account number", "gl account", "code")


_DATE = r"\d{1,4}[/.\-]\d{1,2}[/.\-]\d{1,4}"
_RANGE = re.compile(rf"{_DATE}\D+{_DATE}")


def _has(text: str, terms) -> bool:
    return any(t in text for t in terms)


def headers(rows: list[list[str]], header_row: int, header_rows: int) -> list[str]:
    """Column titles. With more than one row, the upper title spans the blank cells to its right."""
    top = [clean_text(c) for c in rows[header_row - 1]]
    if header_rows == 0:
        return [""] * len(top)
    if header_rows == 1 or header_row >= len(rows):
        return top
    below = [[clean_text(c) for c in r] for r in rows[header_row : header_row - 1 + header_rows]]
    out, group = [], ""
    for i, t in enumerate(top):
        parts = [r[i] for r in below]
        group = t or (group if parts[-1] else "")
        out.append(" / ".join(dict.fromkeys(x for x in (group, *parts) if x)))
    return out


def _side(title: str) -> str | None:
    for side, terms in _SIDE.items():
        if _has(title, terms) or re.search(rf"\b{side[0]}r\b", title):
            return side
    return None


def find_header(rows: list[list[str]], kind: str = ImportKind.trial_balance) -> tuple[int, int]:
    """Best guess at (1-based header row, number of header rows). No header rows when the data starts at once."""
    if kind == ImportKind.chart_of_accounts:
        return _chart_header(rows)
    if kind == ImportKind.customer_ageing:
        told = [sum(ageing.read_title(c) is not None for c in r) for r in rows[:30]]
        return (told.index(max(told)) + 1, 1) if max(told, default=0) > 1 else (1, 1)

    def score(row: list[str]) -> int:
        cells = [fold(c) for c in row if c.strip() and not re.search(r"\d", c) and len(c) < 60]
        words = (*_CODE, "اسم", "name", "نوع", "type", *_SIDE["debit"], *_SIDE["credit"], *_GROUP["closing"], *_GROUP["opening"], *_GROUP["movement"])  # fmt: skip
        return sum(_has(c, words) for c in cells) if len(cells) > 1 else 0

    scores = [score(r) for r in rows[:30]]
    if not any(scores):
        return 1, 1
    best = scores.index(max(scores))

    def sides(i: int) -> int:
        return sum(bool(_side(fold(c))) for c in rows[i]) if 0 <= i < len(rows) else 0

    # The groups may sit right above the titles, or, as Odoo prints them, above one blank row
    above = best - 1
    if above > 0 and not any(c.strip() for c in rows[above]):
        above -= 1
    if above >= 0 and scores[above] and sides(best) >= 2 and not sides(above):
        return above + 1, best - above + 1
    if sides(best) == 0 and sides(best + 1) >= 2:
        return best + 1, 2
    return best + 1, 1


def suggest(kind: str, titles: list[str], sample: list[list[str]] | None = None) -> tuple[dict[str, int], list[str]]:
    """Return (field -> column, fields whose meaning the header leaves open). `sample` is the rows under the header."""
    names = [fold(t) for t in titles]
    found: dict[str, int] = {}
    if kind == ImportKind.chart_of_accounts:
        return _suggest_chart(names, sample or []), []

    if kind == ImportKind.customer_ageing:
        return _suggest_ageing(titles, names, sample or []), []
    if kind in PARTNER_KINDS:
        return _suggest_partners(names, sample or []), []

    unclear: list[int] = []
    bare: list[int] = []  # columns titled only "Balance"
    for i, n in enumerate(names):
        side = _side(n)
        if side and _RANGE.search(titles[i]):  # "01/01/2025 - 31/12/2025" above debit and credit
            found.setdefault(f"movement_{side}", i)
            continue
        group = next((g for g, terms in _GROUP.items() if _has(n, terms)), None)
        if side and group:
            found.setdefault(f"{group}_{side}", i)
        elif side:
            unclear.append(i)
        elif group in ("opening", "closing"):
            if group == "closing" and n in _BARE:
                bare.append(i)
            else:
                found.setdefault(f"{group}_balance", i)
        elif _has(n, _CODE) or n == "رقم":
            found.setdefault("code", i)
        elif _has(n, ("اسم", "name", "description", "البيان", "الحساب")):
            found.setdefault("name", i)
    # Two columns with the same bare title are an opening and a closing balance, in that order, for the user to check
    unsure: list[str] = []
    if len(bare) > 1 and "opening_balance" not in found and "closing_balance" not in found:
        found |= {"opening_balance": bare[0], "closing_balance": bare[-1]}
        unsure = ["opening_balance", "closing_balance"]
    elif bare:
        found.setdefault("closing_balance", bare[0])
    if "account" in names:  # the code when nothing else is, otherwise the name
        found.setdefault("name" if "code" in found else "code", names.index("account"))
    for g in ("opening", "closing"):
        if f"{g}_debit" in found or f"{g}_credit" in found:
            found.pop(f"{g}_balance", None)
    # Bare "Debit / Credit" columns are movements when the file also has balances, otherwise the balance itself.
    group = "movement" if any(f.startswith(("opening", "closing")) for f in found) else "closing"
    ambiguous = [f for f in unsure if f in found]
    for i in unclear:
        f = f"{group}_{_side(names[i])}"
        if f not in found:
            found[f] = i
            ambiguous.append(f)
    if sample:  # a group left entirely blank, as in a partly used template, says nothing rather than zero
        filled = {f for f, i in found.items() if any(r[i].strip() for r in sample)}
        groups = {g for g in _GROUP if any(f.startswith(g) for f in filled)}
        if "closing" in groups or groups >= {"opening", "movement"}:
            found = {f: i for f, i in found.items() if f in ("code", "name") or f.split("_")[0] in groups}
            ambiguous = [f for f in ambiguous if f in found]
    return found, ambiguous


# ---- chart of accounts: titles vary by system, so the cells under them have the last word

_OTHER = {
    "tax", "vat", "currency", "balance", "center", "centre", "date", "branch", "debit", "credit", "status", "active",
    "عمله", "العمله", "ضريبه", "الضريبه", "رصيد", "الرصيد", "مركز", "تاريخ", "فرع", "الفرع", "مدين", "دائن", "الحاله",
}  # fmt: skip
_CODE_TITLES = {
    "main account", "gl account", "g l account", "account", "no", "acct", "id", "رقم", "الرقم", "م", "مسلسل",
}  # fmt: skip
_CODE_WORDS = {"code", "number", "no", "num", "id", "رقم", "الرقم", "كود", "الكود", "رمز", "الرمز", "#"}
_NAME_WORDS = {"name", "اسم", "الاسم", "مسمي", "المسمي"}
_NAME_ALSO = {"description", "title", "text", "account", "البيان", "بيان", "الوصف", "وصف", "الحساب"}
_TYPE_WORDS = {"type", "class", "classification", "category", "subcategory", "نوع", "النوع", "تصنيف", "التصنيف", "فئه", "الفئه", "طبيعه"}
_PARENT_WORDS = {"parent", "الاب", "الاعلي", "الرئيسي", "رئيسي", "father", "master", "يتبع", "الاصلي"}
_GROUP_WORDS = {"group", "مجموعه", "المجموعه"}
_LINE_TITLES = {"بند القوائم الماليه", "بند القوائم", "statement line", "financial statement line"}
_LEVEL_WORDS = {"level", "مستوي", "المستوي"}
# Values that describe the tree or the balance side, not what the account is
_NOT_A_TYPE = {
    "رئيسي", "فرعي", "تحليلي", "عام", "main", "sub", "header", "heading", "detail", "group", "posting", "ledger", "total",
    "begin total", "end total", "مدين", "دائن", "debit", "credit", "dr", "cr", "ميزانيه", "الميزانيه", "قائمه الدخل", "قائمه المركز المالي",
    "balance sheet", "income statement", "profit and loss", "0", "1", "نعم", "لا", "yes", "no", "true", "false",
}  # fmt: skip
_EN = {"english", "انجليزي", "الانجليزي", "الانجليزيه", "بالانجليزيه", "بالانجليزي", "لاتيني", "اللاتيني", "اجنبي", "الاجنبي", "foreign", "latin", "en"}
_AR = {"arabic", "عربي", "العربي", "العربيه", "بالعربيه", "بالعربي", "ar"}


def _role(title: str) -> str | None:
    words = set(title.split())
    if not words or words & _OTHER:
        return None
    if title in _LINE_TITLES:
        return "line"
    if title == "internal group":
        return "type"
    for role, terms in (("level", _LEVEL_WORDS), ("type", _TYPE_WORDS), ("parent", _PARENT_WORDS), ("group", _GROUP_WORDS)):
        if words & terms and title not in _CODE_TITLES:
            return role
    if words & _CODE_WORDS or title in _CODE_TITLES:
        return "code"
    return "name" if words & (_NAME_WORDS | _NAME_ALSO) else None


def _chart_header(rows: list[list[str]]) -> tuple[int, int]:
    best, score = 0, 0
    for i, row in enumerate(rows[:30]):
        cells = [fold(c) for c in row if c.strip()]
        if any(_is_code(c) for c in row) or len(cells) < 1:  # a row that already holds an account
            continue
        roles = {r for c in cells if len(c) < 60 and (r := _role(c))}
        # One lone title counts only when it is the whole row, as in a single "code and name" column
        n = len(roles) if len(roles) > 1 or (len(cells) == 1 and len(cells[0].split()) <= 5) else 0
        if n > score:
            best, score = i, n
    if score:
        return best + 1, 1
    first = next((i for i, r in enumerate(rows[:30]) if any(_is_code(c) or split_code_name(c) for c in r)), 0)
    return (first + 1, 0) if first == 0 else (first, 1)


def _is_code(text: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z]{0,4}[.\-/]?\d[\dA-Za-z.\-/]*", clean_text(text)))


def _suggest_chart(names: list[str], sample: list[list[str]]) -> dict[str, int]:
    sample = sample[:3000]
    # Titles repeated on every printed page are not values
    cells = [[t for r in sample if (t := clean_text(r[i])) and fold(t) != n] for i, n in enumerate(names)]
    # Prepared lines nobody filled in hold a type and a parent only, so accounts are counted by code and name
    named = [i for i, n in enumerate(names) if _role(n) in ("code", "name")]
    lines = max((len(cells[i]) for i in named), default=0) or max(map(len, cells), default=0)

    def share(i: int, test) -> float:
        return sum(map(bool, map(test, cells[i]))) / len(cells[i]) if cells[i] else 0.0

    def codes(i: int) -> bool:
        return not lines or (len(cells[i]) >= lines / 2 and share(i, _is_code) >= 0.8)

    roles: dict[str, list[int]] = {}
    for i, n in enumerate(names):
        if n and (role := _role(n)):
            roles.setdefault(role, []).append(i)
    found: dict[str, int] = {}

    coded = [i for i in roles.get("code", []) if codes(i)]
    # A column called "id" is often an internal number: take it only when nothing better holds codes
    coded.sort(key=lambda i: ("id" in names[i].split(), not set(names[i].split()) & {"account", "الحساب"}))
    both = [i for i in range(len(names)) if share(i, lambda c: _is_code(c) or split_code_name(c)) >= 0.7 and share(i, split_code_name) >= 0.5]
    both = [i for i in both if _role(names[i]) in ("code", "name", None)]
    if coded:
        found["code"] = coded[0]
    elif both:
        found["code_name"] = both[0]
    elif lines:
        taken = {i for r in ("parent", "level") for i in roles.get(r, [])}
        spread = [i for i in range(len(names)) if i not in taken and codes(i) and len(set(cells[i])) >= 0.9 * len(cells[i])]
        spread = [i for i in spread if not set(names[i].split()) & _OTHER]
        if spread:
            found["code"] = spread[0]

    used = lambda: set(found.values())
    titled = [i for i in roles.get("name", []) + roles.get("code", []) if i not in used() and (not lines or share(i, _is_code) < 0.5)]
    titled = [i for i in titled if not lines or cells[i]]
    strong = [i for i in titled if set(names[i].split()) & _NAME_WORDS]
    pool = strong or titled
    if not pool and lines and "code_name" not in found:
        pool = [
            i for i in range(len(names))
            if not names[i] and i not in used() and share(i, lambda c: re.search(r"[^\W\d_]{2}", c)) >= 0.8
            and len(set(cells[i])) >= 0.6 * len(cells[i])
        ]  # fmt: skip
    if "code_name" not in found or strong:
        for i in pool:
            words = set(names[i].split())
            arabic = share(i, is_arabic) >= 0.5 if cells[i] else not words & _EN
            field = "name_en" if words & _EN else "name_ar" if words & _AR or arabic else "name_en"
            found.setdefault(field, i)

    def recognised(i: int) -> float:
        return sum(classes.exact(c) != classes.NOTHING for c in cells[i]) / (lines or 1)

    grouped = [i for i in roles.get("group", []) if not lines or (cells[i] and share(i, lambda c: fold(c) in _NOT_A_TYPE) < 0.8)]
    if not roles.get("type") and any(recognised(i) >= 0.6 for i in grouped):
        roles["type"], grouped = grouped, []
    if grouped:
        found["group"] = grouped[0]
    kinds = [i for i in roles.get("type", []) if not lines or (cells[i] and share(i, lambda c: fold(c) in _NOT_A_TYPE) < 0.8)]
    if kinds:
        # Several candidates: the most detailed wording that is understood
        def detail(i: int) -> float:
            return sum(classes.exact(c).complete for c in cells[i]) / (lines or 1)

        found["type"] = max(kinds, key=lambda i: (round(recognised(i), 1), round(detail(i), 1), -i))
    above = [i for i in roles.get("parent", []) if i not in used() and (not lines or cells[i])]
    if above:
        found["parent_code"] = min(above, key=lambda i: (not set(names[i].split()) & _CODE_WORDS, i))
    if places := roles.get("line"):
        found["line"] = places[0]
    if levels := [i for i in roles.get("level", []) if not lines or share(i, lambda c: re.search(r"\d|ال", c)) >= 0.8]:
        found["level"] = levels[0]
    return found


_PARTNER = ("العميل", "المورد", "الشريك", "عميل", "مورد", "partner", "customer", "supplier", "vendor", "اسم", "name")


def _suggest_partners(names: list[str], sample: list[list[str]]) -> dict[str, int]:
    found: dict[str, int] = {}
    if any(r[0].strip() for r in sample) and names and not names[0]:
        found["partner"] = 0  # Odoo leaves the title of the partner column blank
    sides: dict[str, int] = {}
    for i, n in enumerate(names):
        side, balance = _side(n), _has(n, _GROUP["closing"])
        if side and balance:
            found.setdefault(f"balance_{side}", i)
        elif side and not _has(n, (*_GROUP["opening"], *_GROUP["movement"])):
            sides.setdefault(side, i)
        elif balance and not _has(n, _GROUP["opening"]) and "currency" not in n:
            found.setdefault("balance", i)
        elif _has(n, _PARTNER) and not _has(n, _CODE):
            found.setdefault("partner", i)
    if "balance_debit" in found and "balance_credit" in found:
        found.pop("balance", None)
    elif "balance" not in found and len(sides) == 2:  # the only two amounts in the file
        found |= {f"balance_{s}": i for s, i in sides.items()}
    return found


def _suggest_ageing(titles: list[str], names: list[str], sample: list[list[str]]) -> dict[str, int]:
    found: dict[str, int] = {}
    if any(r[0].strip() for r in sample) and names and not names[0]:
        found["partner"] = 0
    bands = iter(ageing.BANDS)
    for i, n in enumerate(names):
        if isinstance(what := ageing.read_title(titles[i]), str):
            found.setdefault(what, i)
        elif what and (field := next(bands, None)):
            found[field] = i
        elif _has(n, _PARTNER) and not _has(n, _CODE):
            found.setdefault("partner", i)
    return found


def likely_sheet(kind: str, sheets):
    """The first sheet whose columns can be read, so a cover page or instructions do not get in the way."""
    if kind in PARTNER_KINDS:
        needed = {"partner"}
    else:
        needed = {"code", "code_name"} if kind == ImportKind.chart_of_accounts else {"code"}
    for sheet in sheets:
        at, height = find_header(sheet.rows, kind)
        found, _ = suggest(kind, headers(sheet.rows, at, height), sheet.rows[at - 1 + height :])
        if found.keys() & needed and len(found) + ("code_name" in found) > 1:
            return sheet
    return sheets[0]
