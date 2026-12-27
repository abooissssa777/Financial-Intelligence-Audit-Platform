"""The financial statements as an Excel workbook, one sheet per statement, with the accounts behind each line."""

import io
from decimal import Decimal
from urllib.parse import quote

from fastapi import Response
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .engine.lines import LINES
from .engine.partners import OPPOSITE

_GREEN, _FONT = "0F5C4A", "Arial"
_AMOUNT = "#,##0;(#,##0);-"  # whole riyals on the page; the cell keeps the exact amount
_THIN, _DOUBLE = Side(style="thin", color="17231F"), Side(style="double", color="17231F")

_T = {
    "ar": {
        "file": "القوائم المالية {end}.xlsx", "draft": "مسودة - توجد نقاط تحتاج إلى مراجعة، انظر ورقة «ملاحظات»",
        "position": "قائمة المركز المالي", "profit": "قائمة الربح أو الخسارة", "comprehensive": "قائمة الدخل الشامل",
        "equity": "قائمة التغيرات في حقوق الملكية", "cash_flows": "قائمة التدفقات النقدية", "accounts": "تفصيل الحسابات",
        "partners": "أرصدة معروضة منفصلة", "issues": "ملاحظات",
        "sheets": {"position": "المركز المالي", "profit": "الربح أو الخسارة", "comprehensive": "الدخل الشامل", "equity": "حقوق الملكية", "cash_flows": "التدفقات النقدية"},
        "as_at": "كما في {end}", "span": "للفترة من {start} إلى {end}", "from_to": "{start}\nإلى {end}",
        "currency": "المبالغ بـ {currency}، معروضة لأقرب وحدة", "na": "غير متاح", "total": "الإجمالي",
        "acc_head": ("بند القائمة", "رقم الحساب", "اسم الحساب", "الفترة الحالية", "المقارنة"), "indirect": "الطريقة غير المباشرة",
        "acc_note": "المدين موجب والدائن سالب، كما في ميزان المراجعة. حسابات المركز المالي أرصدة، وحسابات الأرباح والخسائر حركة الفترة.",
        "partner_head": ("الاسم", "الرصيد (مدين موجب)", "البند المعروض فيه"), "customer_balances": "عملاء أرصدتهم دائنة", "supplier_balances": "موردون أرصدتهم مدينة",
        "none": "لا توجد ملاحظات", "entries": "توضيحات المستخدم", "entry_head": ("التاريخ", "النوع", "المبلغ", "من", "إلى", "السبب"),
    },
    "en": {
        "file": "Financial statements {end}.xlsx", "draft": "Draft - some points need review, see the “Points to review” sheet",
        "position": "Statement of financial position", "profit": "Statement of profit or loss", "comprehensive": "Statement of comprehensive income",
        "equity": "Statement of changes in equity", "cash_flows": "Statement of cash flows", "accounts": "Accounts behind the lines",
        "partners": "Balances shown separately", "issues": "Points to review",
        "sheets": {"position": "Financial position", "profit": "Profit or loss", "comprehensive": "Comprehensive income", "equity": "Changes in equity", "cash_flows": "Cash flows"},
        "as_at": "As at {end}", "span": "For the period from {start} to {end}", "from_to": "{start}\nto {end}",
        "currency": "Amounts in {currency}, shown to the nearest unit", "na": "Not available", "total": "Total",
        "acc_head": ("Statement line", "Account code", "Account name", "Current", "Comparative"), "indirect": "Indirect method",
        "acc_note": "Debit is positive and credit negative, as in the trial balance. Position accounts are balances; profit or loss accounts are the movement of the period.",
        "partner_head": ("Name", "Balance (debit positive)", "Shown in"), "customer_balances": "Customers with credit balances", "supplier_balances": "Suppliers with debit balances",
        "none": "Nothing to review", "entries": "Explanations by users", "entry_head": ("Date", "Kind", "Amount", "From", "To", "Reason"),
    },
}  # fmt: skip
_KINDS = {
    "reclass": ("إعادة تبويب", "Reclassification"), "dividends": ("توزيعات أرباح", "Dividends"),
    "prior_year": ("تسويات سنوات سابقة", "Prior-year adjustment"), "capitalised": ("تحويل إلى رأس المال", "Transfer to capital"),
}  # fmt: skip
_ISSUES = {
    "st_unbalanced": ("القائمة غير متوازنة، والفرق {difference}", "The position does not balance; difference {difference}"),
    "st_no_profit": ("لا توجد أرصدة إيرادات أو مصروفات. قد يكون الميزان بعد قيود الإقفال", "No income or expense balances. The trial balance may be after closing entries"),
    "st_no_start": ("لا توجد أرصدة بداية الفترة، فلا يمكن إعداد التدفقات النقدية والتغيرات في حقوق الملكية", "No balances for the start of the period, so cash flows and changes in equity cannot be prepared"),
    "st_opening_profit": ("أرباح السنة السابقة لم تكن مقفلة في الأرصدة الافتتاحية، فعُرضت ضمن الأرباح المبقاة", "The previous year's profit was not closed in the opening balances, so it is shown in retained earnings"),
    "st_unexplained": ("حركة على الأرباح المبقاة بمبلغ {amount} حتى {day} تحتاج إلى توضيح", "A movement of {amount} in retained earnings up to {day} needs explaining"),
    "st_cash": ("التدفقات النقدية لا تطابق رصيد النقد، والفرق {difference}", "Cash flows do not agree with the cash balance; difference {difference}"),
    "st_no_movements": ("شراء الأصول وبيعها معروضان بالصافي لعدم توفر الحركة المدينة والدائنة", "Purchases and sales of assets are shown net because debit and credit movements are not available"),
    "st_no_comparative": ("لا يوجد ميزان للفترة المقابلة من السنة السابقة", "No trial balance for the same period of the previous year"),
    "st_no_comparative_position": ("لا توجد أرصدة لتاريخ المقارنة في المركز المالي", "No balances for the comparative date of the financial position"),
    "st_no_customer_balances": ("لم يُستورد كشف أرصدة العملاء، فالأرصدة الدائنة غير مفصولة", "Customer balances are not imported, so credit balances are not separated"),
    "st_no_supplier_balances": ("لم يُستورد كشف أرصدة الموردين، فالأرصدة المدينة غير مفصولة", "Supplier balances are not imported, so debit balances are not separated"),
    "st_gap_customer_balances": ("كشف العملاء لا يطابق الميزان، والفرق {difference}، فلم تُفصل الأرصدة الدائنة", "Customer balances do not agree with the trial balance by {difference}, so credit balances are not separated"),
    "st_gap_supplier_balances": ("كشف الموردين لا يطابق الميزان، والفرق {difference}، فلم تُفصل الأرصدة المدينة", "Supplier balances do not agree with the trial balance by {difference}, so debit balances are not separated"),
    "st_comparative_detail": ("أرصدة العملاء والموردين في عمود المقارنة غير مفصولة، لعدم استيراد كشوفها لذلك التاريخ", "Customer and supplier balances in the comparative column are not separated, because their lists are not imported for that date"),
    "st_suspense": ("حساب مؤقت فيه رصيد {balance} في {day}: «{name}». يُفترض أن يكون صفرًا قبل اعتماد القوائم", "A temporary account holds {balance} at {day}: “{name}”. It should be zero before the statements are final"),
    "st_tax_partner": ("«{name}» ضمن الموردين برصيد مدين {balance}. أكّد البند الذي يُعرض فيه", "“{name}” is among the suppliers with a debit balance of {balance}. Confirm where to show it"),
    "st_reversed": ("بند «{name_ar}» رصيده عكس طبيعته {balance} في {day}. راجع حساباته أو انقله بتوضيح", "“{name_en}” holds {balance} at {day}, opposite to its nature. Review its accounts or move it with an explanation"),
    "st_lease_split": ("التزام الإيجار كله غير متداول. أضف الجزء المستحق خلال سنة إن وجد", "The whole lease liability is non-current. Add the part due within a year, if any"),
}  # fmt: skip


def attachment(name: str, content: bytes) -> Response:
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}"},
    )


def _money(text: str | None) -> Decimal | None:
    return None if text is None else Decimal(text)


class _Book:
    def __init__(self, company, report: dict, lang: str):
        self.t, self.n, self.lang, self.report, self.company = _T[lang], ("ar", "en").index(lang), lang, report, company
        self.wb = Workbook()
        self.wb.remove(self.wb.active)

    def sheet(self, name: str, title: str, sub: str, widths, wide: bool = False):
        ws = self.wb.create_sheet(name)
        ws.sheet_view.rightToLeft = self.lang == "ar"
        ws.sheet_view.showGridLines = False
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        company = self.company.name_ar if self.lang == "ar" else self.company.name_en
        for text, size in ((company, 14), (title, 13), (sub, 11), (self.t["currency"].format(**self.report), 9)):
            self.text(ws, ws.max_row + 1 if ws["A1"].value else 1, 1, text, bold=size > 11, size=size)
        if not self.report["final"]:
            self.text(ws, ws.max_row + 1, 1, self.t["draft"], bold=True, color="A82A22")
        ws.append([])
        ws.page_setup.paperSize, ws.page_setup.orientation = 9, "landscape" if wide else "portrait"
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        return ws

    def text(self, ws, row: int, col: int, value, *, bold=False, size=11, color="17231F", indent=0, wrap=False):
        c = ws.cell(row, col, value)
        if isinstance(value, str):
            c.data_type = "s"  # names come from imported files: one that starts with "=" stays text
        c.font = Font(name=_FONT, bold=bold, size=size, color=color)
        c.alignment = Alignment(vertical="center", indent=indent, wrap_text=wrap, readingOrder=2 if self.lang == "ar" else 1)
        return c

    def head(self, ws, titles) -> None:
        r = ws.max_row + 1
        for i, title in enumerate(titles, 1):
            c = self.text(ws, r, i, title, bold=True, color="FFFFFF", wrap=True)
            c.fill = PatternFill("solid", fgColor=_GREEN)
            if i > 1:
                c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[r].height = 32
        ws.freeze_panes = ws.cell(r + 1, 2)
        ws.print_title_rows = f"{r}:{r}"

    def amounts(self, ws, r: int, values, kind: str, available=None) -> None:
        for i, v in enumerate(values):
            c = ws.cell(r, i + 2)
            missing = available is not None and not available[i]
            c.value = (self.t["na"] if kind == "total" else None) if missing else _money(v)
            c.number_format = _AMOUNT
            c.font = Font(name=_FONT, bold=kind in ("subtotal", "total"), color="8A5300" if kind == "warning" else "17231F")
            c.alignment = Alignment(horizontal="right" if not missing else "center")
            if kind in ("subtotal", "total"):
                c.border = Border(top=_THIN, bottom=_DOUBLE if kind == "total" else None)

    def column(self, c: dict) -> str:
        return str(c["end"]) if c["kind"] == "date" else self.t["from_to"].format(**c)

    def statement(self, key: str) -> None:
        s = self.report["statements"][key]
        span = self.t["as_at" if key == "position" else "span"].format(**self.report)
        ws = self.sheet(self.t["sheets"][key], self.t[key], f"{span} ({self.t['indirect']})" if key == "cash_flows" else span, (58, *(20,) * len(s["columns"])))
        self.head(ws, ["", *map(self.column, s["columns"])])
        for r in s["rows"]:
            n = ws.max_row + 1
            strong = r["kind"] in ("heading", "subtotal", "total")
            self.text(ws, n, 1, r[self.lang], bold=strong, indent=0 if strong else 1, color="8A5300" if r["kind"] == "warning" else "17231F")
            if r["kind"] != "heading":
                self.amounts(ws, n, r["values"], r["kind"], s["available"])

    def equity(self) -> None:
        s = self.report["statements"]["equity"]
        tables = [(c, t) for c, t in zip(s["columns"], s["tables"], strict=True) if t]
        if not tables:
            return
        width = max(len(t["columns"]) for _, t in tables) + 1
        ws = self.sheet(self.t["sheets"]["equity"], self.t["equity"], self.t["span"].format(**self.report), (52, *(20,) * width), wide=True)
        for column, table in tables:
            ws.append([])
            self.text(ws, ws.max_row + 1, 1, self.t["span"].format(**column), bold=True)
            self.head(ws, ["", *(c[self.lang] for c in table["columns"]), self.t["total"]])
            for r in table["rows"]:
                n = ws.max_row + 1
                self.text(ws, n, 1, r[self.lang], bold=r["kind"] in ("subtotal", "total"), color="8A5300" if r["kind"] == "warning" else "17231F")
                self.amounts(ws, n, [*(r["cells"][c["key"]] for c in table["columns"]), r["value"]], r["kind"])
        ws.freeze_panes = None

    def accounts(self) -> None:
        ws = self.sheet(self.t["accounts"], self.t["accounts"], self.t["acc_note"], (44, 16, 52, 20, 20), wide=True)
        self.head(ws, self.t["acc_head"])
        order = {c: i for i, c in enumerate(LINES)}
        rows = sorted(self.report["accounts"], key=lambda a: (order[a["line"]], a["code"]))
        for i, a in enumerate(rows):
            n = ws.max_row + 1
            x = LINES[a["line"]]
            name = (a["name_ar"] or a["name_en"]) if self.lang == "ar" else (a["name_en"] or a["name_ar"])
            for c, v in enumerate((x.ar if self.lang == "ar" else x.en, a["code"], name), 1):
                self.text(ws, n, c, v)
            for c, v in enumerate(a["values"], 4):
                cell = ws.cell(n, c, _money(v))
                cell.number_format, cell.font = "#,##0.00;(#,##0.00);-", Font(name=_FONT)
            if i + 1 == len(rows) or rows[i + 1]["line"] != a["line"]:
                first = next(k for k, y in enumerate(rows) if y["line"] == a["line"])
                self.text(ws, n + 1, 1, self.t["total"], bold=True)
                for c in (4, 5):
                    letter = get_column_letter(c)
                    cell = ws.cell(n + 1, c, f"=SUM({letter}{n - (i - first)}:{letter}{n})")
                    cell.number_format, cell.font = "#,##0.00;(#,##0.00);-", Font(name=_FONT, bold=True)
                    cell.border = Border(top=_THIN)

    def partners(self, books) -> None:
        end = self.report["end"]
        shown = [k for k in OPPOSITE if any(x["kind"] == k for x in self.report["partner_splits"])]
        if not shown:
            return
        ws = self.sheet(self.t["partners"], self.t["partners"], self.t["as_at"].format(**self.report), (56, 24, 40))
        for kind in shown:
            ws.append([])
            self.text(ws, ws.max_row + 1, 1, self.t[kind], bold=True)
            self.head(ws, self.t["partner_head"])
            first = ws.max_row + 1
            for name, balance, _ in books.partners[kind, end].lines:
                if books.is_opposite(kind, balance):
                    x = LINES[books.placements.get((kind, name), OPPOSITE[kind][0])]
                    n = ws.max_row + 1
                    self.text(ws, n, 1, name)
                    ws.cell(n, 2, balance).number_format = "#,##0.00;(#,##0.00);-"
                    self.text(ws, n, 3, x.ar if self.lang == "ar" else x.en)
            n = ws.max_row + 1
            self.text(ws, n, 1, self.t["total"], bold=True)
            c = ws.cell(n, 2, f"=SUM(B{first}:B{n - 1})")
            c.number_format, c.font, c.border = "#,##0.00;(#,##0.00);-", Font(name=_FONT, bold=True), Border(top=_THIN)
        ws.freeze_panes = None

    def issues(self) -> None:
        ws = self.sheet(self.t["issues"], self.t["issues"], "", (100, 22, 20, 34, 34, 60), wide=True)
        shown = [i for i in self.report["issues"] if i["code"] in _ISSUES]
        for i in shown:
            params = {k: f"{Decimal(v):,.2f}" if k not in ("name", "name_ar", "name_en", "day") else v for k, v in i["params"].items()}
            self.text(ws, ws.max_row + 1, 1, "• " + _ISSUES[i["code"]][self.n].format(**params), wrap=True)
        if not shown:
            self.text(ws, ws.max_row + 1, 1, self.t["none"])
        if self.report["entries"]:
            ws.append([])
            self.text(ws, ws.max_row + 1, 1, self.t["entries"], bold=True)
            self.head(ws, self.t["entry_head"])
            title = lambda c: (LINES[c].ar if self.lang == "ar" else LINES[c].en) if c else None
            for e in self.report["entries"]:
                n = ws.max_row + 1
                for c, v in enumerate((str(e["as_of"]), _KINDS[e["kind"]][self.n], None, title(e["from_line"]), title(e["to_line"]), e["reason"]), 1):
                    self.text(ws, n, c, v)
                ws.cell(n, 3, _money(e["amount"])).number_format = "#,##0.00;(#,##0.00);-"
        ws.freeze_panes = None


def workbook(books, report: dict, lang: str) -> tuple[str, bytes]:
    b = _Book(books.company, report, lang)
    b.statement("position")
    b.statement("profit")
    if any(report["statements"]["comprehensive"]["available"]):
        b.statement("comprehensive")
    b.equity()
    if any(report["statements"]["cash_flows"]["available"]):
        b.statement("cash_flows")
    b.accounts()
    b.partners(books)
    b.issues()
    f = io.BytesIO()
    b.wb.save(f)
    return b.t["file"].format(**report), f.getvalue()
