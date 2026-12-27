"""The financial statements as an Excel workbook: one sheet per statement, then one per statement with what each figure is
made of, then the account list with the line each account was linked to."""

import io
import re
from decimal import Decimal
from urllib.parse import quote
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import Response
from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .brand import Brand
from .engine import statements as st
from .engine.lines import LINES
from .engine.partners import OPPOSITE
from .reporting import Columns

_FONT = "Arial"
_AMOUNT = "#,##0;(#,##0);-"  # whole riyals on the page; the cell keeps the exact amount
_FORMULA = re.compile(r'<c r="(?P<at>[A-Z]+\d+)"(?P<style>(?: s="\d+")?)>(?P<formula><f>[^<]*</f>)<v ?/?>(?:</v>)?</c>')
_THIN, _DOUBLE = Side(style="thin", color="17231F"), Side(style="double", color="17231F")

_T = {
    "ar": {
        "file": "القوائم المالية {end}.xlsx", "draft": "مسودة - توجد نقاط تحتاج إلى مراجعة، انظر ورقة «ملاحظات»",
        "position": "قائمة المركز المالي", "profit": "قائمة الربح أو الخسارة", "comprehensive": "قائمة الدخل الشامل",
        "equity": "قائمة التغيرات في حقوق الملكية", "cash_flows": "قائمة التدفقات النقدية", "accounts": "ربط الحسابات بالقوائم",
        "partners": "أرصدة معروضة منفصلة", "issues": "ملاحظات",
        "sheets": {"position": "المركز المالي", "profit": "الربح أو الخسارة", "comprehensive": "الدخل الشامل", "equity": "حقوق الملكية", "cash_flows": "التدفقات النقدية"},
        "as_at": "كما في {end}", "span": "للفترة من {start} إلى {end}", "from_to": "{start}\nإلى {end}",
        "currency": "المبالغ بـ {currency}، معروضة لأقرب وحدة", "exact": "المبالغ بـ {currency}", "na": "غير متاح", "total": "الإجمالي",
        "acc_head": ("اسم الحساب", "رقم الحساب", "القائمة", "البند المربوط به", "رصيد أول الفترة", "رصيد آخر الفترة"), "indirect": "الطريقة غير المباشرة",
        "acc_note": "المدين موجب والدائن سالب، كما في ميزان المراجعة",
        "detail": "تفصيل {name}", "detail_note": "المبالغ هنا بإشارة القائمة نفسها، ومجموع كل بند يساوي رقمه في القائمة",
        "detail_head": ("البيان", "رقم الحساب", "كيف دخل في الرقم"), "check": "مطابق للقائمة؟", "yes": "مطابق", "no": "غير مطابق",
        "partner_head": ("الاسم", "الرصيد (مدين موجب)", "البند المعروض فيه"), "customer_balances": "عملاء أرصدتهم دائنة", "supplier_balances": "موردون أرصدتهم مدينة",
        "none": "لا توجد ملاحظات", "entries": "توضيحات المستخدم", "entry_head": ("التاريخ", "النوع", "المبلغ", "من", "إلى", "السبب"),
    },
    "en": {
        "file": "Financial statements {end}.xlsx", "draft": "Draft - some points need review, see the “Points to review” sheet",
        "position": "Statement of financial position", "profit": "Statement of profit or loss", "comprehensive": "Statement of comprehensive income",
        "equity": "Statement of changes in equity", "cash_flows": "Statement of cash flows", "accounts": "Accounts to statements",
        "partners": "Balances shown separately", "issues": "Points to review",
        "sheets": {"position": "Financial position", "profit": "Profit or loss", "comprehensive": "Comprehensive income", "equity": "Changes in equity", "cash_flows": "Cash flows"},
        "as_at": "As at {end}", "span": "For the period from {start} to {end}", "from_to": "{start}\nto {end}",
        "currency": "Amounts in {currency}, shown to the nearest unit", "exact": "Amounts in {currency}", "na": "Not available", "total": "Total",
        "acc_head": ("Account name", "Account code", "Statement", "Linked to line", "Opening balance", "Closing balance"), "indirect": "Indirect method",
        "acc_note": "Debit is positive and credit negative, as in the trial balance",
        "detail": "{name} - detail", "detail_note": "Amounts carry the sign of the statement, and each line adds up to its figure there",
        "detail_head": ("Item", "Account code", "How it enters the figure"), "check": "Agrees?", "yes": "Agrees", "no": "Differs",
        "partner_head": ("Name", "Balance (debit positive)", "Shown in"), "customer_balances": "Customers with credit balances", "supplier_balances": "Suppliers with debit balances",
        "none": "Nothing to review", "entries": "Explanations by users", "entry_head": ("Date", "Kind", "Amount", "From", "To", "Reason"),
    },
}  # fmt: skip
_KINDS = {
    "reclass": ("إعادة تبويب", "Reclassification"), "dividends": ("توزيعات أرباح", "Dividends"),
    "prior_year": ("تسويات سنوات سابقة", "Prior-year adjustment"), "capitalised": ("تحويل إلى رأس المال", "Transfer to capital"),
    "asset_payables": ("المستحق لموردي الأصول", "Owed to asset suppliers"), "asset_receivables": ("المتبقي على مشتري الأصول", "Owed by buyers of assets"),
    "asset_financed": ("أصول موّلها قرض مباشرة", "Assets financed directly by a loan"), "loans_received": ("قروض استُلمت نقدًا", "Loans received in cash"),
    "lease_due": ("الجزء المتداول من التزام الإيجار", "Current part of the lease liability"), "loans_due": ("الجزء المتداول من القروض", "Current part of loans"),
}  # fmt: skip
# How an amount was read from the books, by the sources it came from
_READ = {
    ("end",): ("رصيد آخر الفترة", "Closing balance"), ("start",): ("رصيد أول الفترة", "Opening balance"),
    ("end", "start"): ("تغير الرصيد خلال الفترة", "Change in the balance"), ("result",): ("مبلغ الفترة", "Amount of the period"),
    ("credit",): ("الحركة الدائنة: تكلفة ما استُبعد", "Credits: cost taken out"), ("debit",): ("الحركة المدينة: مجمع استهلاك ما استُبعد", "Debits: depreciation taken out"),
    ("end", "start", "credit"): ("الحركة المدينة: الإضافات", "Debits: additions"), ("end", "start", "debit"): ("الحركة الدائنة: استهلاك الفترة", "Credits: depreciation of the period"),
}  # fmt: skip
_FIGURES = {
    "profit_ytd": ("ربح السنة حتى تاريخه، من قائمة الربح أو الخسارة", "Profit for the year to date, from profit or loss"),
    "net_profit": ("صافي الربح، من قائمة الربح أو الخسارة", "Net profit, from profit or loss"),
    "profit_before_zakat": ("الربح قبل الزكاة، من قائمة الربح أو الخسارة", "Profit before zakat, from profit or loss"),
    "unclosed_profit": ("ربح السنة السابقة الذي لم يُقفل بعد", "Last year's profit, not closed yet"),
}  # fmt: skip
_FIGURES |= {f"profit_ytd_{x}": _FIGURES["profit_ytd"] for x in ("start", "end")}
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
"st_ask_asset_payables": ("شراء الأصول ({amount}) معروض كأنه مدفوع كله. لم يُحدد المستحق لموردي الأصول أول الفترة وآخرها", "Purchases of assets ({amount}) are shown as fully paid. The amounts owed to asset suppliers at the start and end are not given"),
    "st_ask_asset_receivables": ("متحصلات بيع الأصول ({amount}) معروضة كأنها قُبضت كلها. لم يُحدد المتبقي على المشترين أول الفترة وآخرها", "Proceeds from assets sold ({amount}) are shown as fully received. The amounts buyers owe at the start and end are not given"),
    "st_ask_loans_received": ("القروض معروضة بالصافي. لم يُحدد ما استُلم منها نقدًا خلال الفترة", "Loans are shown net. The amount received in cash in the period is not given"),
    "st_ask_lease_due": ("التزام الإيجار ({amount}) كله غير متداول. لم يُحدد الجزء المستحق خلال سنة", "The whole lease liability ({amount}) is non-current. The part due within a year is not given"),
    "st_ask_loans_due": ("القروض ({amount}) كلها غير متداولة. لم يُحدد الجزء المستحق خلال سنة", "All loans ({amount}) are non-current. The part due within a year is not given"),
    "st_ask_comparative": ("عمود المقارنة تنقصه إجابات عن الأصول أو القروض أو الإيجارات", "The comparative column lacks answers about assets, loans or leases"),
    "st_over_line": ("المبلغ المكتوب {amount} في {day} أكبر من رصيد البند الذي يضمه {held}", "The amount given, {amount} at {day}, is more than the balance of its line, {held}"),
    "st_over_due": ("الجزء المستحق خلال سنة {amount} في {day} أكبر من الالتزام كله {held}، فلم يُطبق", "The part due within a year, {amount} at {day}, is more than the whole liability, {held}, so it is not applied"),
    "st_loans_exceed": ("القروض المستلمة المكتوبة أقل من زيادة رصيد القروض بمبلغ {amount} حتى {day}", "Loans received are less than the increase in loan balances by {amount} up to {day}"),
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
    def __init__(self, company, report: dict, lang: str, brand: Brand):
        self.logo, self.shades = brand.logo, {k: v[1:].upper() for k, v in brand.shades.items()}
        self.t, self.n, self.lang, self.report, self.company = _T[lang], ("ar", "en").index(lang), lang, report, company
        self.at: dict[tuple[str, str], tuple[str, int]] = {}  # (statement, row key) -> sheet and row it is printed on
        self.results: dict[tuple[str, str], Decimal | str] = {}  # (sheet, cell) -> what its formula gives
        self.wb = Workbook()
        self.wb.remove(self.wb.active)

    def sheet(self, name: str, title: str, sub: str, widths, wide: bool = False, exact: bool = False):
        ws = self.wb.create_sheet(name)
        ws.sheet_view.rightToLeft = self.lang == "ar"
        ws.sheet_view.showGridLines = False
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        company = self.company.name_ar if self.lang == "ar" else self.company.name_en
        for text, size in ((company, 14), (title, 13), (sub, 11), (self.t["exact" if exact else "currency"].format(**self.report), 9)):
            self.text(ws, ws.max_row + 1 if ws["A1"].value else 1, 1, text, bold=size > 11, size=size)
        if not self.report["final"]:
            self.text(ws, ws.max_row + 1, 1, self.t["draft"], bold=True, color="A82A22")
        if self.logo:
            image = Image(io.BytesIO(self.logo))
            fit = min(150 / image.width, 62 / image.height)
            image.width, image.height = image.width * fit, image.height * fit
            ws.add_image(image, f"{get_column_letter(len(widths))}1")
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
            c.fill = PatternFill("solid", fgColor=self.shades["main"])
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
            self.at[key, r["key"]] = ws.title, n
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

    def detail(self, key: str, books, columns: list[tuple[st.Period | None, list[dict]]]) -> None:
        """Every figure of one statement, opened to the accounts, explanations and answers it is the sum of.

        `columns` has the period behind each column and the rows computed from it, which carry their parts.
        """
        titles: dict[str, str] = {}
        found: dict[str, dict] = {}  # row key -> item -> (sources, amount in each column)
        for n, (p, rows) in enumerate(columns):
            for r in rows:
                if not r["parts"]:
                    continue
                titles.setdefault(r["key"], r[self.lang])
                items = found.setdefault(r["key"], {})
                for item, (amount, sources) in st.details(p, books.mapping, r["parts"]).items():
                    known, amounts = items.get(item, (sources, [Decimal(0)] * len(columns)))
                    amounts[n] += amount
                    items[item] = known, amounts
        # In the order of the statement itself, where a row may exist in one column only
        order = [r["key"] for r in self.report["statements"][key]["rows"]] if key != "equity" else sorted(titles, key="closing".__eq__)
        name = self.t["sheets"][key]
        ws = self.sheet(self.t["detail"].format(name=name), self.t["detail"].format(name=self.t[key]), self.t["detail_note"], (58, 16, 34, *(20,) * len(columns), 16), wide=True, exact=True)
        heads = self.report["statements"][key]["columns"]
        self.head(ws, [*self.t["detail_head"], *map(self.column, heads), *([self.t["check"]] if key != "equity" else [])])
        ws.sheet_properties.outlinePr.summaryBelow = False
        for k in (k for k in order if found.get(k)):
            top = ws.max_row + 1
            self.text(ws, top, 1, titles[k], bold=True)
            items = sorted(found[k].items(), key=lambda x: self.sort(books, x[0]))
            for (kind, i), (sources, amounts) in items:
                n = ws.max_row + 1
                code, label, how = self.describe(books, kind, i, sources)
                self.text(ws, n, 1, label, indent=2)
                self.text(ws, n, 2, code)
                self.text(ws, n, 3, how, color="5C6A65")
                for c, v in enumerate(amounts):
                    self.exact(ws, n, c + 4, v if columns[c][0] else None)
                ws.row_dimensions[n].outlineLevel = 1
            last = ws.max_row
            for c in range(len(columns)):
                letter = get_column_letter(c + 4)
                if columns[c][0]:
                    self.formula(ws, top, c + 4, f"=SUM({letter}{top + 1}:{letter}{last})", sum((x[c] for _, x in found[k].values()), Decimal(0)))
            for c in range(1, len(columns) + (5 if key != "equity" else 4)):
                ws.cell(top, c).fill = PatternFill("solid", fgColor=self.shades["soft"])
            if place := self.at.get((key, k)):
                sheet, r = place
                same = ",".join(f"ABS({get_column_letter(c + 4)}{top}-'{sheet}'!{get_column_letter(c + 2)}{r})<0.005" for c in range(len(columns)) if columns[c][0])
                agrees = all(abs(sum(x[c] for _, x in found[k].values()) - (self.wb[sheet].cell(r, c + 2).value or 0)) < Decimal("0.005") for c in range(len(columns)) if columns[c][0])
                self.formula(ws, top, len(columns) + 4, f'=IF(AND({same}),"{self.t["yes"]}","{self.t["no"]}")', self.t["yes" if agrees else "no"])
                self.wb[sheet].cell(r, 1).hyperlink = f"#'{ws.title}'!A{top}"

    def exact(self, ws, row: int, col: int, value, bold: bool = False) -> None:
        c = ws.cell(row, col, value)
        c.number_format, c.font = "#,##0.00;(#,##0.00);-", Font(name=_FONT, bold=bold)

    def formula(self, ws, row: int, col: int, text: str, value) -> None:
        """A live formula that also carries its result, for Excel's protected view and phones, which do not calculate."""
        self.exact(ws, row, col, text, bold=True)
        self.results[ws.title, ws.cell(row, col).coordinate] = value

    def content(self) -> bytes:
        saved, out = io.BytesIO(), io.BytesIO()
        self.wb.save(saved)
        paths = {f"xl/worksheets/sheet{n}.xml": ws.title for n, ws in enumerate(self.wb.worksheets, 1)}

        def fill(title: str, m: re.Match) -> str:
            value = self.results.get((title, m["at"]))
            if value is None:
                return m[0]
            kind = ' t="str"' if isinstance(value, str) else ""
            return f'<c r="{m["at"]}"{m["style"]}{kind}>{m["formula"]}<v>{escape(str(value))}</v></c>'

        with ZipFile(saved) as old, ZipFile(out, "w", ZIP_DEFLATED) as new:
            for x in old.infolist():
                data = old.read(x)
                if title := paths.get(x.filename):
                    data = _FORMULA.sub(lambda m, title=title: fill(title, m), data.decode()).encode()
                new.writestr(x, data)
        return out.getvalue()

    def sort(self, books, item: tuple[str, str]):
        kind, i = item
        return (("account", "figure", "entry").index(kind), books.accounts[i].code if kind == "account" else i)

    def describe(self, books, kind: str, i: str, sources) -> tuple[str | None, str, str]:
        """Code, name and reading of one item behind a figure."""
        if kind == "account":
            a = books.accounts[i]
            name = (a.name_ar or a.name_en) if self.lang == "ar" else (a.name_en or a.name_ar)
            return a.code, name, _READ[sources][self.n]
        if kind == "figure":
            return None, _FIGURES[i][self.n], ""
        partner, _, line = i.partition(":")
        if partner in OPPOSITE:
            return None, f"{self.t[partner]}: {self.line(line)}", self.t["partners"]
        e = next(e for e in books.entries if str(e.id) == i)
        return None, f"{_KINDS[e.kind][self.n]}: {e.reason}", self.t["entries"]

    def line(self, code: str) -> str:
        return LINES[code].ar if self.lang == "ar" else LINES[code].en

    def accounts(self) -> None:
        ws = self.sheet(self.t["accounts"], self.t["accounts"], self.t["acc_note"], (52, 16, 24, 52, 20, 20), wide=True, exact=True)
        self.head(ws, self.t["acc_head"])
        for a in self.report["accounts"]:
            n = ws.max_row + 1
            name = (a["name_ar"] or a["name_en"]) if self.lang == "ar" else (a["name_en"] or a["name_ar"])
            statement = "profit" if LINES[a["line"]].block == "profit_or_loss" else "position"
            for c, v in enumerate((name, a["code"], self.t["sheets"][statement], self.line(a["line"])), 1):
                self.text(ws, n, c, v)
            self.exact(ws, n, 5, _money(a["start"]))
            self.exact(ws, n, 6, _money(a["closing"]))
        ws.auto_filter.ref = f"A{ws.max_row - len(self.report['accounts'])}:F{ws.max_row}"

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
            self.formula(ws, n, 2, f"=SUM(B{first}:B{n - 1})", sum((ws.cell(x, 2).value for x in range(first, n)), Decimal(0)))
            ws.cell(n, 2).border = Border(top=_THIN)
        ws.freeze_panes = None

    def issues(self) -> None:
        ws = self.sheet(self.t["issues"], self.t["issues"], "", (100, 22, 20, 34, 34, 60), wide=True)
        shown = [i for i in self.report["issues"] if i["code"] in _ISSUES]
        for i in shown:
            params = {k: f"{Decimal(v):,.2f}" if v and k not in ("name", "name_ar", "name_en", "day") else v for k, v in i["params"].items()}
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


def workbook(books, columns: Columns, report: dict, lang: str, brand: Brand) -> tuple[str, bytes]:
    b = _Book(books.company, report, lang, brand)
    m, now, before = books.mapping, columns.now, columns.before
    shown = [k for k in ("position", "profit", "comprehensive", "equity", "cash_flows") if k == "equity" or any(report["statements"][k]["available"])]
    for key in shown:
        b.equity() if key == "equity" else b.statement(key)

    def rows(f, p: st.Period | None) -> tuple[st.Period | None, list[dict]]:
        found = f(p, m) if p else None
        found = found["rows"] if isinstance(found, dict) else found
        return (p, found) if found else (None, [])

    position = lambda s: rows(lambda p, m: st.position(p.end, m), s and st.Period(s))
    whole = [rows(st.profit_or_loss, columns.whole)] if columns.whole else []
    for key, behind in {
        "position": [position(now.end), position(columns.other)],
        "profit": [rows(st.profit_or_loss, now), rows(st.profit_or_loss, before), *whole],
        "comprehensive": [rows(st.comprehensive_income, x) for x in (now, before) if not report["statements"]["comprehensive"]["no_other"]],
        "cash_flows": [rows(st.cash_flows, now), rows(st.cash_flows, before)],
        "equity": [rows(st.changes_in_equity, now), rows(st.changes_in_equity, before)],
    }.items():  # fmt: skip
        if any(p for p, _ in behind):
            b.detail(key, books, behind)
    b.accounts()
    b.partners(books)
    b.issues()
    return b.t["file"].format(**report), b.content()
