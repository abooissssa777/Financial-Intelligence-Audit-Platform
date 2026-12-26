"""Deterministic validation of an imported chart of accounts."""

from collections import Counter
from dataclasses import dataclass

from .numbers import clean_text
from .trial_balance import SourceRow, issue

FIELDS = ("code", "name_ar", "name_en", "type", "parent_code")

# Exact terms only. Anything else stays unclassified until a user confirms it.
TYPE_TERMS = {
    "asset": {"asset", "assets", "أصل", "أصول", "اصول", "الأصول", "الاصول", "موجودات"},
    "liability": {"liability", "liabilities", "التزام", "التزامات", "الالتزامات", "خصوم", "الخصوم", "مطلوبات", "المطلوبات"},
    "equity": {"equity", "حقوق ملكية", "حقوق الملكية", "حقوق المساهمين", "حقوق الشركاء"},
    "income": {"income", "revenue", "revenues", "إيراد", "ايراد", "إيرادات", "ايرادات", "الإيرادات", "الايرادات"},
    "expense": {"expense", "expenses", "مصروف", "مصروفات", "المصروفات", "مصاريف", "المصاريف"},
}  # fmt: skip
_LOOKUP = {term: kind for kind, terms in TYPE_TERMS.items() for term in terms}


@dataclass
class ChartLine:
    row_no: int
    code: str
    name_ar: str | None
    name_en: str | None
    type: str | None
    parent_code: str | None


def check_mapping(mapped: set[str]) -> str | None:
    if "code" not in mapped:
        return "mapping_code_required"
    if not mapped & {"name_ar", "name_en"}:
        return "mapping_name_required"
    return None


def validate(rows: list[SourceRow], existing: dict[str, dict], mapped: set[str]):
    """`existing` maps code -> stored fields. Returns (lines, row_issues, batch_issues)."""
    lines: list[ChartLine] = []
    row_issues: dict[int, list[dict]] = {}
    for row in rows:
        if row.excluded:
            continue
        v = {f: clean_text(row.values.get(f)) for f in FIELDS}
        problems = []
        if not v["code"] and not any(v.values()):
            row_issues[row.row_no] = [issue("label_row", "error")]
            continue
        if not v["code"]:
            problems.append(issue("missing_code", "error", "code"))
        if not v["name_ar"] and not v["name_en"]:
            problems.append(issue("missing_name", "error", "name_ar" if "name_ar" in mapped else "name_en"))
        if len(v["code"]) > 50 or len(v["parent_code"]) > 50:
            problems.append(issue("code_too_long", "error", "code"))
        if len(v["name_ar"]) > 300 or len(v["name_en"]) > 300:
            problems.append(issue("name_too_long", "error", "name_ar"))
        kind = _LOOKUP.get(v["type"].lower())
        if v["type"] and not kind:
            problems.append(issue("type_unrecognised", "warning", "type", value=v["type"]))
        old = existing.get(v["code"])
        if not kind and not (old and old["type"]) and not v["type"]:
            problems.append(issue("type_missing", "warning", "type"))
        line = ChartLine(
            row.row_no, v["code"], v["name_ar"] or None, v["name_en"] or None, kind, v["parent_code"] or None
        )
        if old:
            changed = changes(line, old)
            if changed:
                problems.append(issue("account_changes", "warning", None, fields=sorted(changed)))
        row_issues[row.row_no] = problems
        lines.append(line)

    counts = Counter(ln.code for ln in lines if ln.code)
    parents = {c: a["parent_code"] for c, a in existing.items()}
    parents |= {ln.code: ln.parent_code or parents.get(ln.code) for ln in lines if ln.code}
    for ln in lines:
        if counts.get(ln.code, 0) > 1:
            row_issues[ln.row_no].append(issue("duplicate_code", "error", "code", count=counts[ln.code]))
        if ln.parent_code:
            if ln.parent_code not in parents:
                row_issues[ln.row_no].append(
                    issue("parent_not_found", "error", "parent_code", value=ln.parent_code)
                )
            elif in_cycle(ln.code, parents):
                row_issues[ln.row_no].append(issue("parent_cycle", "error", "parent_code"))
    return lines, row_issues, [] if lines else [issue("no_rows", "error")]


def in_cycle(code: str, parents: dict[str, str | None]) -> bool:
    seen, at = set(), code
    while at and at not in seen:
        seen.add(at)
        at = parents.get(at)
        if at == code:
            return True
    return False


def changes(line: ChartLine, old: dict) -> dict:
    """Fields the file would change. A blank cell never erases a stored value."""
    return {
        f: getattr(line, f)
        for f in ("name_ar", "name_en", "type", "parent_code")
        if getattr(line, f) is not None and getattr(line, f) != old[f]
    }
