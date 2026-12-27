"""The financial analysis as an Excel workbook: ratios, both comparisons and what moved net profit."""

import io
from decimal import Decimal

from openpyxl.styles import Alignment, Border, Font

from .brand import Brand
from .engine.lines import LINES
from .statement_file import _AMOUNT, _DOUBLE, _FONT, _THIN, _Book, _money

_T = {
    "ar": {
        "file": "التحليل المالي {end}.xlsx", "ratios": "النسب المالية", "profit": "تحليل الربح أو الخسارة", "position": "تحليل المركز المالي",
        "moved": "ما غيّر صافي الربح", "span": "للفترة من {start} إلى {end}، مقارنة بالفترة من {compare_start} إلى {compare_end}",
        "as_at": "كما في {end}، مقارنة مع {compare_end}",
        "head": ("المؤشر", "الفترة الحالية", "فترة المقارنة", "التغير", "التغير %", "الحالة", "المعادلة", "القراءة", "ما يجب الانتباه له", "حدود البيانات"),
        "units": {"times": "مرة", "percent": "%", "days": "يوم", "amount": ""},
        "status": {"alarm": "يحتاج انتباهًا", "worse": "تراجع", "better": "تحسّن", "steady": "مستقر", "neutral": "", "none": "لا يُحسب"},
        "table": ("البند", "الفترة الحالية", "فترة المقارنة", "التغير", "التغير %", "{base} - الحالية", "{base} - المقارنة"),
        "of_revenue": "% من الإيرادات", "of_assets": "% من الأصول", "before": "صافي ربح فترة المقارنة", "now": "صافي ربح الفترة الحالية",
        "effect": ("السبب", "الأثر على صافي الربح"), "movers": "أكثر الحسابات أثرًا", "movers_head": ("الحساب", "الفترة الحالية", "فترة المقارنة", "الأثر على الربح", "رقم الحساب", "بند القائمة"),
    },
    "en": {
        "file": "Financial analysis {end}.xlsx", "ratios": "Financial ratios", "profit": "Profit or loss analysis", "position": "Financial position analysis",
        "moved": "What moved net profit", "span": "For the period from {start} to {end}, compared with {compare_start} to {compare_end}",
        "as_at": "As at {end}, compared with {compare_end}",
        "head": ("Measure", "Current", "Comparative", "Change", "Change %", "Status", "Formula", "Reading", "What to watch", "Data limits"),
        "units": {"times": "times", "percent": "%", "days": "days", "amount": ""},
        "status": {"alarm": "Needs attention", "worse": "Declined", "better": "Improved", "steady": "Steady", "neutral": "", "none": "Not calculated"},
        "table": ("Line", "Current", "Comparative", "Change", "Change %", "{base} - current", "{base} - comparative"),
        "of_revenue": "% of revenue", "of_assets": "% of assets", "before": "Net profit, comparative period", "now": "Net profit, current period",
        "effect": ("Reason", "Effect on net profit"), "movers": "Accounts with the largest effect", "movers_head": ("Account", "Current", "Comparative", "Effect on profit", "Account code", "Statement line"),
    },
}  # fmt: skip
_FORMATS = {"times": "#,##0.00;(#,##0.00)", "percent": "#,##0.0;(#,##0.0)", "days": "#,##0;(#,##0)", "amount": _AMOUNT}
_PERCENT = '#,##0.0"%";(#,##0.0"%");-'


def say(reading: dict, lang: str, unit: str) -> str:
    """The sentence with its figure, rounded the way the figure is shown."""
    places = {"times": ",.2f", "percent": ",.1f", "days": ",.0f", "amount": ",.0f"}[unit]
    return reading[lang].format(value=format(Decimal(reading["value"]), places))


class _Analysis(_Book):
    def __init__(self, company, found: dict, lang: str, brand: Brand):
        super().__init__(company, found, lang, brand)
        self.a = _T[lang]
        self.span, self.as_at = (self.a[k].format(**found) for k in ("span", "as_at"))

    def number(self, ws, r: int, c: int, value, fmt: str, bold: bool = False):
        cell = ws.cell(r, c, _money(value))
        cell.number_format, cell.font = fmt, Font(name=_FONT, bold=bold, color="17231F")
        cell.alignment = Alignment(horizontal="right", vertical="top")
        return cell

    def ratios(self) -> None:
        ws = self.sheet(self.a["ratios"], self.a["ratios"], self.span, (40, 18, 18, 16, 12, 16, 46, 46, 52, 60), wide=True)
        self.head(ws, self.a["head"])
        for g in self.report["groups"]:
            self.text(ws, ws.max_row + 1, 1, g[self.lang], bold=True, color=self.shades["main"])
            for m in (m for m in self.report["ratios"] if m["group"] == g["key"]):
                n, unit = ws.max_row + 1, self.a["units"][m["unit"]]
                texts = {
                    1: f"{m[self.lang]} ({unit})" if unit else m[self.lang], 6: self.a["status"][m["status"]], 7: m["formula"][self.lang],
                    8: say(m["reading"], self.lang, m["unit"]) if m["reading"] else None, 9: m["risk"][self.lang],
                    10: "\n".join(x[self.lang] for x in m["limits"]) or None,
                }  # fmt: skip
                for c, v in texts.items():
                    self.text(ws, n, c, v, wrap=True, color="A82A22" if c == 6 and m["status"] == "alarm" else "17231F").alignment = Alignment(
                        vertical="top", wrap_text=True, readingOrder=2 if self.lang == "ar" else 1, indent=1 if c == 1 else 0
                    )
                for c, v in enumerate((*m["values"], m["change"]), 2):
                    self.number(ws, n, c, v, _FORMATS[m["unit"]])
                self.number(ws, n, 5, m["change_pct"], _PERCENT)
                longest = max(len(line) / w for c, w in ((7, 46), (8, 46), (9, 52)) for line in (texts[c] or "").split("\n"))
                limits = sum(1 + len(line) // 60 for line in (texts[10] or "").split("\n"))
                ws.row_dimensions[n].height = 15 * max(1 + int(longest), limits)

    def table(self, key: str, sub: str, base: str) -> None:
        ws = self.sheet(self.a[key], self.a[key], sub, (58, 20, 20, 20, 12, 18, 18), wide=True)
        self.head(ws, [x.format(base=self.a[base]) for x in self.a["table"]])
        for r in self.report["tables"][key]:
            n, strong = ws.max_row + 1, r["kind"] != "line"
            self.text(ws, n, 1, r[self.lang], bold=strong, indent=0 if strong else 1)
            if r["kind"] == "heading":
                continue
            cells = [self.number(ws, n, c, v, _AMOUNT, strong) for c, v in enumerate((*r["values"], r["change"]), 2)]
            cells += [self.number(ws, n, c, v, _PERCENT, strong) for c, v in enumerate((r["change_pct"], *r["shares"]), 5)]
            for cell in cells if r["kind"] in ("subtotal", "total") else ():
                cell.border = Border(top=_THIN, bottom=_DOUBLE if r["kind"] == "total" else None)

    def moved(self) -> None:
        b = self.report["bridge"]
        if not b:
            return
        ws = self.sheet(self.a["moved"], self.a["moved"], self.span, (58, 20, 20, 20, 18, 44), wide=True)
        self.head(ws, self.a["effect"])
        rows = [(self.a["before"], b["before"], True), *((x[self.lang], x["effect"], False) for x in b["steps"]), (self.a["now"], b["now"], True)]
        for title, value, strong in rows:
            n = ws.max_row + 1
            self.text(ws, n, 1, title, bold=strong, indent=0 if strong else 1)
            self.number(ws, n, 2, value, _AMOUNT, strong)
        ws.append([])
        self.text(ws, ws.max_row + 1, 1, self.a["movers"], bold=True)
        self.head(ws, self.a["movers_head"])
        for x in self.report["movers"]:
            n, line = ws.max_row + 1, LINES[x["line"]]
            name = (x["name_ar"] or x["name_en"]) if self.lang == "ar" else (x["name_en"] or x["name_ar"])
            self.text(ws, n, 1, name)
            for c, v in enumerate((*x["values"], x["effect"]), 2):
                self.number(ws, n, c, v, _AMOUNT)
            self.text(ws, n, 5, x["code"])
            self.text(ws, n, 6, line.ar if self.lang == "ar" else line.en)
        ws.freeze_panes = None


def analysis_workbook(company, found: dict, lang: str, brand: Brand) -> tuple[str, bytes]:
    b = _Analysis(company, found | {"entries": []}, lang, brand)
    b.ratios()
    b.table("profit", b.span, "of_revenue")
    b.table("position", b.as_at, "of_assets")
    b.moved()
    b.issues()
    f = io.BytesIO()
    b.wb.save(f)
    return b.a["file"].format(**found), f.getvalue()
