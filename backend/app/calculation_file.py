"""What the reports of the zakat and doubtful debts calculations share: steps with a live formula and its explanation."""

from decimal import Decimal

from openpyxl.styles import Alignment, Border, PatternFill

from .brand import Brand
from .statement_file import _DOUBLE, _THIN, _Book

MUTED = "5C6A65"


class CalculationBook(_Book):
    def __init__(self, company, found: dict, lang: str, brand: Brand):
        super().__init__(company, found | {"entries": [], "issues": []}, lang, brand)

    def say(self, texts: tuple[str, str], **params) -> str:
        return texts[self.n].format(**params)

    def both(self, x: dict, key: str = "") -> str:
        """The Arabic or the English of a pair of fields, whichever exists."""
        ar, en = x[f"{key}ar"], x[f"{key}en"]
        return (ar or en) if self.lang == "ar" else (en or ar)

    def note(self, ws, r: int, c: int, text: str | None, width: int, color: str = MUTED) -> None:
        """A sentence that wraps, with room for all of it."""
        self.text(ws, r, c, text, size=10, color=color, wrap=True)
        lines = sum(1 + len(x) // max(width - 4, 1) for x in (text or "").split("\n"))
        ws.row_dimensions[r].height = max(ws.row_dimensions[r].height or 0, 18, 14 * lines + 4)

    def step(self, ws, r: int, title: str, formula, value: Decimal | str, *, article: str = "", why: str = "", strong: bool = False, last: bool = False) -> None:
        """One line of the calculation: what it is, the live formula, the article it follows and how it is worked out."""
        self.text(ws, r, 1, title, bold=strong, wrap=True)
        if isinstance(formula, str):
            self.formula(ws, r, 2, formula, value, strong)
        else:
            self.exact(ws, r, 2, value, strong)
        ws.cell(r, 2).alignment = Alignment(horizontal="right", vertical="center")
        self.text(ws, r, 3, article, size=10, color=MUTED).alignment = Alignment(horizontal="center", vertical="center")
        self.note(ws, r, 4, why, 90)
        if strong:
            for c in (1, 2):
                ws.cell(r, c).border = Border(top=_THIN, bottom=_DOUBLE if last else None)
                ws.cell(r, c).fill = PatternFill("solid", fgColor=self.shades["soft"])

    def section(self, ws, text: str) -> int:
        r = ws.max_row + 2
        self.text(ws, r, 1, text, bold=True, size=12, color=self.shades["main"])
        return r + 1

    def explain(self, name: str, title: str, lines: list[str], links: list[tuple[str, str]] = ()) -> None:
        ws = self.sheet(name, title, "", (130,))
        for n, line in enumerate(lines, 1):
            r = ws.max_row + 1
            self.note(ws, r, 1, f"{n}. {line}", 120, "17231F")
        for text, url in links:
            c = self.text(ws, ws.max_row + (2 if text == links[0][0] else 1), 1, text, color="1F5FA8")
            c.hyperlink = url
