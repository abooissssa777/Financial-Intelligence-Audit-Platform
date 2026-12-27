"""Deterministic reading and validation of an imported chart of accounts.

Systems describe the same tree in different ways: a parent column holding a code or a name, a level column, or only
the numbering itself. All of them end up as a code, names, a parent and a class. Whatever was not written in the
account's own row is reported as a note, so the user sees where it came from.
"""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from os.path import commonprefix

from . import classes, lines
from .classes import NOTHING, Class
from .numbers import clean_text, fold
from .trial_balance import SourceRow, issue

FIELDS = ("code", "code_name", "name_ar", "name_en", "type", "group", "parent_code", "level", "line")
STORED = ("name_ar", "name_en", "type", "section", "is_contra", "group_name", "parent_code", "statement_line")
_NO_PARENT = {"", "0", "none", "null", "root", "لا يوجد", "بدون"}  # folded: "-" is blank by then
_HEADER_WORDS = {"code", "account code", "account no", "account number", "رقم الحساب", "رمز الحساب", "كود الحساب", "الكود", "الرمز"}
_ORDINALS = {"الاول": 1, "الثاني": 2, "الثالث": 3, "الرابع": 4, "الخامس": 5, "السادس": 6}
_CODE_FIRST = re.compile(r"^\[?(\d[\d.\-/]*?)\]?\s*[-–—:|]?\s*([^\d\s\-–—:|./\]].*)$")
_CODE_LAST = re.compile(r"^(.*?[^\d\s\-–—:|(\[])\s*[-–—:|(\[]\s*(\d[\d.\-/]*)[)\]]?$")


@dataclass
class ChartLine:
    row_no: int
    code: str
    name_ar: str | None
    name_en: str | None
    type: str | None = None
    parent_code: str | None = None
    section: str | None = None
    is_contra: bool | None = None
    group_name: str | None = None
    statement_line: str | None = None

    @property
    def name(self) -> str:
        return self.name_ar or self.name_en or ""


def check_mapping(mapped: set[str]) -> str | None:
    if not mapped & {"code", "code_name"}:
        return "mapping_code_required"
    if not mapped & {"name_ar", "name_en", "code_name"}:
        return "mapping_name_required"
    return None


def split_code_name(text: str) -> tuple[str, str] | None:
    """ "1101 - Cash", "[1101] Cash" or "Cash (1101)" as ("1101", "Cash")."""
    text = clean_text(text)
    if m := _CODE_FIRST.match(text):
        return m[1].rstrip(".-/"), m[2]
    if m := _CODE_LAST.match(text):
        return m[2], m[1]
    return None


def is_arabic(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06ff" for ch in text)


def _bare(group: str) -> str:
    """A group's name without its number."""
    pair = split_code_name(group)
    return pair[1] if pair else group


def _level(text: str) -> int | None:
    if m := re.search(r"\d+", text):
        return int(m[0])
    return next((n for w, n in _ORDINALS.items() if w in fold(text)), None)


@dataclass
class _Cells:
    row_no: int
    v: dict[str, str]
    heading: Class  # class named by the last heading row above


class Chart:
    """The tree in one file, joined with the accounts already stored.

    `existing` maps code -> stored fields. `choices` holds what the user confirmed: a class for a code and everything
    under it ("a:12"), for a type wording ("v:bank"), for one of the system's own groups ("g:asset:1104 advances"), or
    for a run of codes ("p:asset:12"). "l:1201" holds the statement line of one account. Only an answer about the account itself can go against the file.
    """

    def __init__(self, rows: list[SourceRow], existing: dict[str, dict], mapped: set[str], choices: dict | None = None):
        self.existing, self.mapped = existing, mapped
        self.chosen_lines = {k[2:]: v for k, v in (choices or {}).items() if k.startswith("l:")}
        self.choices = {k: c for k, v in (choices or {}).items() if k[:2] != "l:" and (c := classes.parse(v))}
        self.issues: dict[int, list[dict]] = {}
        self.lines: list[ChartLine] = []
        self.cells: dict[int, _Cells] = {}
        self._read(rows)
        self.by_code = {ln.code: ln for ln in self.lines if ln.code}
        self.counts = Counter(ln.code for ln in self.lines if ln.code)
        self._parents()
        self.parent_of = {c: a["parent_code"] for c, a in existing.items()} | {
            c: ln.parent_code for c, ln in self.by_code.items()
        }
        self.has_children = {p for p in self.parent_of.values() if p}
        self.holds_groups = {self.parent_of.get(c) for c in self.has_children}
        self.flat = self._flat_prefixes()
        self._memo: dict[tuple[str, bool], tuple[Class, str | None]] = {}

    # ---- rows

    def _read(self, rows: list[SourceRow]) -> None:
        heading = NOTHING
        for row in rows:
            v = {f: clean_text(row.values.get(f)) for f in FIELDS}
            if v["code_name"]:
                code, name = split_code_name(v["code_name"]) or ("", v["code_name"])
                v["code"] = v["code"] or code
                if not v["name_ar"] and not v["name_en"]:
                    v["name_ar" if is_arabic(name) else "name_en"] = name
            name = v["name_ar"] or v["name_en"]
            if not v["code"]:
                # A line such as "Current assets" above its accounts names the class of what follows
                if (c := classes.exact(name)) != NOTHING:
                    heading = c
                alone = sum(bool(x.strip()) for x in row.raw) <= 1 and not v["type"] and not v["parent_code"]
                if not row.excluded and (c != NOTHING or alone or not (name or v["type"] or v["parent_code"])):
                    note = "heading_row" if c != NOTHING else "label_row"
                    self.issues[row.row_no] = [issue(note, "info" if c != NOTHING else "error")]
                    continue
            if row.excluded:
                continue
            if fold(v["code"]) in _HEADER_WORDS:  # printed reports repeat their titles on every page
                self.issues[row.row_no] = [issue("title_row", "info")]
                continue
            self.issues[row.row_no] = self._limits(v)
            self.cells[row.row_no] = _Cells(row.row_no, v, heading)
            self.lines.append(
                ChartLine(
                    row.row_no, v["code"], v["name_ar"] or None, v["name_en"] or None, group_name=v["group"][:300] or None
                )  # fmt: skip
            )

    def _limits(self, v: dict[str, str]) -> list[dict]:
        out = []
        if not v["code"]:
            out.append(issue("missing_code", "error", "code"))
        if not v["name_ar"] and not v["name_en"]:
            out.append(issue("missing_name", "error", "name_ar" if "name_ar" in self.mapped else "name_en"))
        if len(v["code"]) > 50 or len(v["parent_code"]) > 300:
            out.append(issue("code_too_long", "error", "code"))
        if len(v["name_ar"]) > 300 or len(v["name_en"]) > 300:
            out.append(issue("name_too_long", "error", "name_ar"))
        return out

    # ---- parents

    def _parents(self) -> None:
        names: dict[str, set[str]] = defaultdict(set)
        for code, a in self.existing.items():
            for n in (a["name_ar"], a["name_en"]):
                names[fold(n)].add(code)
        for ln in self.lines:
            if ln.code:
                for n in (ln.name_ar, ln.name_en):
                    names[fold(n)].add(ln.code)
        known = self.by_code.keys() | self.existing.keys()
        # In a numbered tree most accounts sit under a shorter number. A few that merely start alike are neighbours.
        above_of = {} if self.mapped & {"parent_code", "level", "group"} else {
            c: p for c in self.by_code if (p := self._numbered_under(c, known))
        }  # fmt: skip
        numbered = len(above_of) * 2 >= len(self.by_code)
        path: list[tuple[int, str]] = []  # the open branch while reading levels from top to bottom
        for ln in self.lines:
            notes, v = self.issues[ln.row_no], self.cells[ln.row_no].v
            stored = self.existing.get(ln.code, {}).get("parent_code")
            text = v["parent_code"]
            level = _level(v["level"]) if v["level"] else None
            above = None
            if level is not None and ln.code:
                while path and path[-1][0] >= level:
                    path.pop()
                above = path[-1][1] if path else None
                path.append((level, ln.code))
            if text in known:
                ln.parent_code = text
            elif fold(text) not in _NO_PARENT:
                found = names.get(fold(text), set()) - {ln.code}
                if not found and (pair := split_code_name(text)) and pair[0] in known:
                    found = {pair[0]}
                if len(found) == 1:
                    ln.parent_code = next(iter(found))
                    notes.append(issue("parent_by_name", "info", "parent_code", value=text, above=ln.parent_code))
                else:
                    code = "parent_ambiguous" if found else "parent_not_found"
                    notes.append(issue(code, "error", "parent_code", value=text))
                    ln.parent_code = stored
            elif stored:
                ln.parent_code = stored
            elif above and above != ln.code:
                ln.parent_code = above
                notes.append(issue("parent_by_level", "info", "parent_code", above=above))
            elif numbered and (above := above_of.get(ln.code)):
                ln.parent_code = above
                notes.append(issue("parent_by_number", "info", "parent_code", above=above))

    def _numbered_under(self, code: str, known) -> str | None:
        """11 is above 1101, and 1.2 is above 1.2.3. Only when an account with the shorter number exists."""
        if not re.fullmatch(r"\d+(?:[.\-/]\d+)*", code):
            return None
        parts = re.split(r"([.\-/])", code)
        shorter = ["".join(parts[:i]) for i in range(len(parts) - 2, 0, -2)] or [code[:i] for i in range(len(code) - 1, 0, -1)]
        above = next((c for c in shorter if c in known), None)
        if not above:
            return None
        own, theirs = self._written(code).type, self._written(above).type
        return None if own and theirs and own != theirs else above

    # ---- classes

    def _written(self, code: str) -> Class:
        """What the file's own cell says, or else what is stored."""
        c = NOTHING
        if ln := self.by_code.get(code):
            c = classes.exact(self.cells[ln.row_no].v["type"], cell=True)
        if a := self.existing.get(code):
            c = c.fill(Class(a["type"], a["section"], a["is_contra"] or None))
        return c

    def _names(self, code: str) -> list[str]:
        if ln := self.by_code.get(code):
            return [n for n in (ln.name_ar, ln.name_en) if n]
        a = self.existing.get(code, {})
        return [n for n in (a.get("name_ar"), a.get("name_en")) if n]

    def resolve(self, code: str, chosen: bool = True) -> tuple[Class, str | None]:
        """(class, code of the account above that supplied part of it). `chosen=False` leaves out the user's choices."""
        chain, at = [], code
        while at and (at, chosen) not in self._memo and at not in chain:
            chain.append(at)
            at = self.parent_of.get(at)
        above, source = self._memo.get((at, chosen), (NOTHING, None)) if at else (NOTHING, None)
        for c in reversed(chain):
            above, source = self._one(c, chosen, above, source, self.parent_of.get(c))
            self._memo[(c, chosen)] = (above, source)
        return above, source

    def _one(self, code: str, chosen: bool, above: Class, source: str | None, parent: str | None):
        ln = self.by_code.get(code)
        cells = self.cells[ln.row_no] if ln else None
        pick = lambda key: self.choices.get(key, NOTHING) if chosen else NOTHING
        own = pick(f"a:{code}")
        if own.complete and code not in self.has_children:
            return own, None
        c = classes.exact(cells.v["type"], cell=True) if cells else NOTHING
        if cells and cells.v["type"] and c == NOTHING:
            c = pick(f"v:{fold(cells.v['type'])}")
        c = c.fill(own).fill(self._written(code))
        named = next((n for n in map(classes.exact, self._names(code)) if n != NOTHING), NOTHING)
        if named.type == "equity" or not named.section:
            c = c.fill(named)  # "Equity" kept under a "Liabilities" heading is still equity
        before = c
        c = c.fill(above)
        source = (source or parent) if c != before else None
        if cells and (group := cells.v["group"]):
            c = c.fill(pick(self._group_key(group, c.type))).fill(classes.exact(_bare(group)))
        c = c.fill(named)
        if cells:
            c = c.fill(cells.heading)
        if code in self.flat:
            c = c.fill(pick(self._run(code)))
        if c.contra is None and any(classes.offsets(n, c.type) for n in self._names(code)):
            c = c._replace(contra=True)
        return c, source

    # ---- groups the user decides on

    def _flat_prefixes(self) -> dict[str, str]:
        """For accounts with no group above them, the run of codes each belongs to, e.g. 1101 -> "asset:11"."""
        self._memo, self.flat = {}, {}
        alone: dict[str, list[str]] = defaultdict(list)
        for code in self.by_code:
            if code not in self.has_children and re.match(r"\d", code) and self._group_above(code) is None:
                alone[self.resolve(code, chosen=False)[0].type or ""].append(code)
        out = {}
        for kind, codes in alone.items():
            shared = commonprefix(codes) if len(codes) > 1 else ""
            size = max(2, len(shared) + (1 if kind else 2))
            out |= {c: f"{kind}:{c[:size]}" for c in codes}
        return out

    @staticmethod
    def _group_key(group: str, kind: str | None) -> str:
        return f"g:{kind or ''}:{fold(group)}"

    def _run(self, code: str) -> str:
        return f"p:{self.flat[code]}"

    def _group_above(self, code: str) -> str | None:
        """The highest account above that still means one section: not "Assets" itself, but the groups under it."""
        chain, at = [], self.parent_of.get(code)
        while at and at not in chain and at != code:
            chain.append(at)
            at = self.parent_of.get(at)
        for c in reversed(chain):
            broad = any(classes.exact(n) != NOTHING and not classes.exact(n).section for n in self._names(c))
            if not broad and not (c == chain[-1] and c in self.holds_groups):
                return c
        return None

    def groups(self, limit: int | None = 300) -> list[dict]:
        """Accounts the file leaves open, gathered so that one answer settles a whole group."""
        found: dict[str, dict] = {}
        doubts: list[dict] = []
        for ln in self.lines:
            if not ln.code or ln.code in self.has_children:
                continue
            base, _ = self.resolve(ln.code, chosen=False)
            if base.complete:
                if likely := classes.doubt(self._names(ln.code), base):
                    doubts.append(self._doubt(ln, base, likely))
                continue
            text, group = self.cells[ln.row_no].v["type"], self.cells[ln.row_no].v["group"]
            if group:
                key, label = self._group_key(group, base.type), group
            elif text and classes.exact(text, cell=True) == NOTHING:
                key, label = f"v:{fold(text)}", text
            elif above := self._group_above(ln.code):
                key, label = f"a:{above}", " / ".join(self._names(above)[:1])
            elif ln.code in self.flat:
                key, label = self._run(ln.code), ""
            else:
                key, label = f"a:{ln.code}", ln.name
            g = found.setdefault(key, {"key": key, "label": label, "type": base.type, "accounts": []})
            if g["type"] != base.type:
                g["type"] = None
            g["accounts"].append(ln)
        out = []
        for g in found.values():
            accounts, kind = g["accounts"], g["type"]
            each = {ln.code: classes.suggest([ln.name_ar, ln.name_en], kind) for ln in accounts}
            hint = classes.suggest([g["label"]], kind) if g["key"][0] in "avg" else None
            likely = {h.removesuffix("_contra") for h in each.values() if h}
            # A few telling names do not speak for a large group of unknown ones
            known = sum(h is not None for h in each.values()) * 2 >= len(each)
            settled = all(self.resolve(ln.code)[0].complete for ln in accounts)
            chosen = self.choices.get(g["key"])
            out.append(
                {
                    "key": g["key"], "label": g["label"], "type": kind, "count": len(accounts), "settled": settled,
                    "chosen": chosen.key if chosen else None,
                    "file": None, "suggested": hint or (next(iter(likely)) if known and len(likely) == 1 else None),
                    "mixed": len(likely) > 1,
                    "accounts": [
                        {
                            "key": f"a:{ln.code}", "code": ln.code, "name_ar": ln.name_ar, "name_en": ln.name_en,
                            "suggested": each[ln.code],
                            "chosen": c.key if (c := self.choices.get(f"a:{ln.code}")) else None,
                        }
                        for ln in accounts[:limit]
                    ],
                }
            )  # fmt: skip
        return doubts + out

    def _doubt(self, ln: ChartLine, base: Class, likely: str) -> dict:
        chosen = self.choices.get(f"a:{ln.code}")
        return {
            "key": f"a:{ln.code}", "label": f"{ln.code} {ln.name}", "type": None, "count": 1, "settled": chosen is not None,
            "chosen": chosen.key if chosen else None, "suggested": likely, "mixed": False, "file": base.key, "accounts": [],
        }  # fmt: skip

    # ---- statement lines

    def _line(self, ln: ChartLine) -> str | None:
        """What the user chose for the account, or else what the file's own column says."""
        return self.chosen_lines.get(ln.code) or lines.read(self.cells[ln.row_no].v["line"])

    def placements(self) -> list[dict]:
        """Every account that can carry a balance, under the group a person knows it by, with its line or a likely one."""
        likely = {
            a["code"]: a["suggested"] or g["suggested"] for g in self.groups(limit=None) for a in g["accounts"]
        }  # fmt: skip
        out = []
        for ln in self.lines:
            if not ln.code or ln.code in self.has_children:
                continue
            above = self._group_above(ln.code)
            group = self.cells[ln.row_no].v["group"] or (self._names(above)[0] if above else "")
            c, _ = self.resolve(ln.code)
            full = c.fill(classes.parse(likely[ln.code])) if likely.get(ln.code) else c
            line = self._line(ln) or self.existing.get(ln.code, {}).get("statement_line")
            if line and not lines.allowed(line, c.type):
                line = None
            suggested = None if line else lines.suggest(full.type, full.section, bool(full.contra), " ".join(self._names(ln.code)), group)
            at = line or suggested
            out.append({
                "code": ln.code, "name_ar": ln.name_ar, "name_en": ln.name_en, "type": c.type, "section": c.section, "group": group,
                "line": line, "suggested": suggested, "differs": bool(at and c.type) and lines.differs(at, c.type, c.section),
            })  # fmt: skip
        self._follow_neighbours(out)
        return out

    def _follow_neighbours(self, accounts: list[dict]) -> None:
        """A name such as a person's says nothing by itself, but accounts numbered beside it usually do."""
        near: dict[tuple, Counter] = defaultdict(Counter)

        def around(a: dict):
            if a["group"]:
                yield "group", a["group"]
            for size in range(len(a["code"]) - 1, 2, -1):
                yield "code", a["code"][:size]

        for a in accounts:
            if at := a["line"] or a["suggested"]:
                for key in around(a):
                    near[key][at] += 1
        for a in accounts:
            if a["line"] or a["suggested"]:
                continue
            for key in around(a):
                total = near[key].total()
                if total < 3:
                    continue
                line, count = near[key].most_common(1)[0]
                if count >= 0.8 * total and lines.allowed(line, a["type"]):
                    a["suggested"] = line
                    a["differs"] = bool(a["type"]) and lines.differs(line, a["type"], a["section"])
                break

    # ---- result

    def validate(self):
        for ln in self.lines:
            notes, text = self.issues[ln.row_no], self.cells[ln.row_no].v["type"]
            c, source = self.resolve(ln.code) if ln.code else (classes.exact(text, cell=True), None)
            line = self._line(ln)
            if line and not lines.allowed(line, c.type):
                notes.append(issue("line_not_allowed", "warning", "line", value=lines.LINES[line].ar, type=c.type))
                line = None
            elif not line and (named := self.cells[ln.row_no].v["line"]):
                notes.append(issue("line_unknown", "warning", "line", value=named))
            if line:  # the line says what the file left open
                c = c.fill(Class(*lines.placed(line)))
            ln.type, ln.section, ln.is_contra, ln.statement_line = c.type, c.section, c.contra, line
            written = classes.exact(text, cell=True)
            if ln.code and not line and f"a:{ln.code}" not in self.choices and classes.doubt(self._names(ln.code), c):
                notes.append(issue("class_doubt", "warning", "type", **{"class": c.key}))
            if not c.type:
                notes.append(
                    issue("type_unrecognised", "warning", "type", value=text) if text else issue("type_missing", "warning", "type")
                )
            elif not c.complete and not line and ln.code not in self.has_children:
                notes.append(issue("section_missing", "warning", "type", type=c.type))
            old = self.existing.get(ln.code)
            if not old and c.type and source and self._written(ln.code).fill(c) != self._written(ln.code):
                notes.append(issue("class_from_parent", "info", "type", **{"class": c.key}, above=source))
            elif not old and c.type and (written.type, written.section) != (c.type, c.section):
                notes.append(issue("class_set", "info", "type", **{"class": c.key}))
            if c.contra and not (source or written.contra):
                notes.append(issue("contra", "info", "type"))
            if old and (changed := changes(ln, old)):
                notes.append(issue("account_changes", "warning", None, fields=sorted(changed)))
            if self.counts.get(ln.code, 0) > 1:
                notes.append(issue("duplicate_code", "error", "code", count=self.counts[ln.code]))
            if ln.parent_code and in_cycle(ln.code, self.parent_of):
                notes.append(issue("parent_cycle", "error", "parent_code"))
        return self.lines, self.issues, [] if self.lines else [issue("no_rows", "error")]


def validate(rows: list[SourceRow], existing: dict[str, dict], mapped: set[str], choices: dict | None = None):
    """Returns (lines, row issues, batch issues)."""
    return Chart(rows, existing, mapped, choices).validate()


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
    new = {f: getattr(line, f) for f in STORED if getattr(line, f) is not None and getattr(line, f) != old[f]}
    if "type" in new and old["section"] and not line.section:
        new["section"] = None  # the old section belongs to the old type
    return new
