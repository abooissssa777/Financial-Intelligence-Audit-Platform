"""What the Excel files share: their look, live formulas that also carry their results, and the points to review."""

import io
import re
from decimal import Decimal
from urllib.parse import quote
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import Response
from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.views import Selection

from .brand import Brand
from .engine.lines import LINES

_FONT = "Arial"
_AMOUNT = "#,##0;(#,##0);-"  # whole riyals on the page; the cell keeps the exact amount
_FORMULA = re.compile(r'<c r="(?P<at>[A-Z]+\d+)"(?P<style>(?: s="\d+")?)>(?P<formula><f>[^<]*</f>)<v ?/?>(?:</v>)?</c>')
_THIN, _DOUBLE = Side(style="thin", color="17231F"), Side(style="double", color="17231F")

_T = {
    "ar": {
        "file": "القوائم المالية {end}.xlsx", "approved": "قوائم معتمدة - اعتمدها {by} بتاريخ {on}", "draft": "مسودة - توجد نقاط تحتاج إلى مراجعة، انظر ورقة «ملاحظات»",
        "position": "قائمة المركز المالي", "profit": "قائمة الربح أو الخسارة", "comprehensive": "قائمة الدخل الشامل",
        "equity": "قائمة التغيرات في حقوق الملكية", "cash_flows": "قائمة التدفقات النقدية",
        "partners": "أرصدة معروضة منفصلة", "issues": "ملاحظات",
        "sheets": {"position": "المركز المالي", "profit": "الربح أو الخسارة", "comprehensive": "الدخل الشامل", "equity": "حقوق الملكية", "cash_flows": "التدفقات النقدية"},
        "as_at": "كما في {end}", "span": "للفترة من {start} إلى {end}", "from_to": "{start}\nإلى {end}",
        "currency": "المبالغ بـ {currency}، معروضة لأقرب وحدة", "exact": "المبالغ بـ {currency}", "na": "غير متاح", "total": "الإجمالي",
        "indirect": "الطريقة غير المباشرة",
        "yes": "مطابق", "no": "غير مطابق",
        "partner_head": ("الاسم", "الرصيد (مدين موجب)", "البند المعروض فيه"), "customer_balances": "عملاء أرصدتهم دائنة", "supplier_balances": "موردون أرصدتهم مدينة",
        "none": "لا توجد ملاحظات", "entries": "توضيحات المستخدم", "entry_head": ("التاريخ", "النوع", "المبلغ", "من", "إلى", "السبب"),
    },
    "en": {
        "file": "Financial statements {end}.xlsx", "approved": "Approved by {by} on {on}", "draft": "Draft - some points need review, see the “Points to review” sheet",
        "position": "Statement of financial position", "profit": "Statement of profit or loss", "comprehensive": "Statement of comprehensive income",
        "equity": "Statement of changes in equity", "cash_flows": "Statement of cash flows",
        "partners": "Balances shown separately", "issues": "Points to review",
        "sheets": {"position": "Financial position", "profit": "Profit or loss", "comprehensive": "Comprehensive income", "equity": "Changes in equity", "cash_flows": "Cash flows"},
        "as_at": "As at {end}", "span": "For the period from {start} to {end}", "from_to": "{start}\nto {end}",
        "currency": "Amounts in {currency}, shown to the nearest unit", "exact": "Amounts in {currency}", "na": "Not available", "total": "Total",
        "indirect": "Indirect method",
        "yes": "Agrees", "no": "Differs",
        "partner_head": ("Name", "Balance (debit positive)", "Shown in"), "customer_balances": "Customers with credit balances", "supplier_balances": "Suppliers with debit balances",
        "none": "Nothing to review", "entries": "Explanations by users", "entry_head": ("Date", "Kind", "Amount", "From", "To", "Reason"),
    },
}  # fmt: skip
_KINDS = {
    "reclass": ("إعادة تبويب", "Reclassification"), "dividends": ("توزيعات أرباح", "Dividends"),
    "prior_year": ("تسويات سنوات سابقة", "Prior-year adjustment"), "capitalised": ("تحويل إلى رأس المال", "Transfer to capital"),
    "asset_payables": ("المستحق لموردي الأصول", "Owed to asset suppliers"), "asset_receivables": ("المتبقي على مشتري الأصول", "Owed by buyers of assets"),
    "asset_financed": ("أصول موّلها قرض مباشرة", "Assets financed directly by a loan"), "loans_received": ("قروض استُلمت نقدًا", "Loans received in cash"),
    "interest_payables": ("تكاليف تمويل مستحقة لم تُدفع", "Finance costs owed"), "non_cash": ("عملية دون نقد", "Transaction without cash"),
    "lease_due": ("الجزء المتداول من التزام الإيجار", "Current part of the lease liability"), "loans_due": ("الجزء المتداول من القروض", "Current part of loans"),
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
    "st_opposite": ("داخل بند «{name_ar}» أرصدة معكوسة مجموعها {amount} في {day} (عدد الحسابات {count})، خُصمت من بقية البند", "“{name_en}” at {day} is net of balances on the opposite side totalling {amount} (accounts: {count})"),
    "st_animals": ("حسابات مواشٍ معروضة ضمن المخزون (عددها {count}) برصيد {amount}. المعيار الدولي 41 يعرضها أصولًا حيوية", "Livestock accounts shown in inventories ({count}) hold {amount}. IAS 41 shows them as biological assets"),
    "st_ask_non_cash": ("حركة الاستثمارات ({amount}) معروضة كأنها نقد. إن كان جزء منها دون نقد، مثل ضم شركة، فلم يُسجل ذلك", "The movement in investments ({amount}) is shown as cash. If part of it was not, as when a company is merged, that is not recorded"),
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


def file_name(end, lang: str) -> str:
    return _T[lang]["file"].format(end=end)


def attachment(name: str, content: bytes) -> Response:
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}"},
    )


def settle_views(wb: Workbook) -> None:
    """One selection for each pane of a sheet, and no more.

    openpyxl adds selections each time panes are frozen and keeps them when they are released. Excel then finds a
    selection in a pane that is not there, and offers to repair the file.
    """
    for ws in wb.worksheets:
        frozen, ws.sheet_view.selection = ws.freeze_panes, [Selection()]
        ws.sheet_view.pane = None
        ws.freeze_panes = frozen


def _money(text: str | None) -> Decimal | None:
    return None if text is None else Decimal(text)


class _Book:
    def __init__(self, company, report: dict, lang: str, brand: Brand):
        self.logo, self.shades = brand.logo, {k: v[1:].upper() for k, v in brand.shades.items()}
        self.t, self.n, self.lang, self.report, self.company = _T[lang], ("ar", "en").index(lang), lang, report, company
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
        if approval := self.report.get("approval"):
            on = approval["at"].astimezone().date()
            self.text(ws, ws.max_row + 1, 1, self.t["approved"].format(by=approval["by"], on=on), bold=True, color="0B6A51")
        elif not self.report["final"]:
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

    def head(self, ws, titles) -> int:
        """The titles of a table, on the next row of the sheet. Returns that row."""
        r = ws.max_row + 1
        for i, title in enumerate(titles, 1):
            c = self.text(ws, r, i, title, bold=True, color="FFFFFF", wrap=True)
            c.fill = PatternFill("solid", fgColor=self.shades["main"])
            if i > 1:
                c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[r].height = 32
        ws.freeze_panes = ws.cell(r + 1, 2)
        ws.print_title_rows = f"{r}:{r}"
        return r

    def exact(self, ws, row: int, col: int, value, bold: bool = False) -> None:
        c = ws.cell(row, col, value)
        c.number_format, c.font = "#,##0.00;(#,##0.00);-", Font(name=_FONT, bold=bold)

    def formula(self, ws, row: int, col: int, text: str, value, bold: bool = False) -> None:
        """A live formula that also carries its result, for Excel's protected view and phones, which do not calculate."""
        self.exact(ws, row, col, text, bold=bold)
        self.results[ws.title, ws.cell(row, col).coordinate] = value

    def content(self) -> bytes:
        saved, out = io.BytesIO(), io.BytesIO()
        settle_views(self.wb)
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

    def line(self, code: str) -> str:
        return LINES[code].ar if self.lang == "ar" else LINES[code].en

    def issues(self) -> None:
        ws = self.sheet(self.t["issues"], self.t["issues"], "", (100, 22, 20, 34, 34, 60), wide=True)
        shown = [i for i in self.report["issues"] if i["code"] in _ISSUES]
        for i in shown:
            params = {k: f"{Decimal(v):,.2f}" if v and k not in ("name", "name_ar", "name_en", "day", "count", "ids", "from_line", "to_line") else v for k, v in i["params"].items()}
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
