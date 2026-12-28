"""Excel files for the user to fill in. Each one goes back through the same import as any other file."""

import io
from copy import copy

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

from ..engine.lines import LINES

SPARE = 8  # lines left to fill under each group

# code, Arabic, English, class, statement line of the accounts under it. A group's parent is the nearest shorter code.
GROUPS = [
    ("1", "الأصول", "Assets", "asset", None),
    ("11", "الأصول المتداولة", "Current assets", "asset_current", None),
    ("111", "النقد والبنوك", "Cash and banks", "asset_current", "cash"),
    ("112", "العملاء والذمم المدينة", "Trade receivables", "asset_current", "receivables_gross"),
    ("113", "مخصص خسائر الائتمان المتوقعة", "Allowance for expected credit losses", "asset_current_contra", "receivables_allowance"),
    ("114", "المخزون", "Inventory", "asset_current", "inventory_cost"),
    ("115", "دفعات مقدمة للموردين", "Advances to suppliers", "asset_current", "supplier_advances_gross"),
    ("116", "مصروفات مقدمة وأرصدة مدينة أخرى", "Prepayments and other receivables", "asset_current", "prepayments"),
    ("12", "الأصول غير المتداولة", "Non-current assets", "asset_non_current", None),
    ("121", "ممتلكات وآلات ومعدات", "Property, plant and equipment", "asset_non_current", "ppe_cost"),
    ("122", "مجمع الاستهلاك", "Accumulated depreciation", "asset_non_current_contra", "ppe_depreciation"),
    ("123", "أصول غير ملموسة", "Intangible assets", "asset_non_current", "intangibles_cost"),
    ("124", "استثمارات", "Investments", "asset_non_current", "investments"),
    ("125", "أصول حق الاستخدام", "Right-of-use assets", "asset_non_current", "rou_cost"),
    ("2", "الالتزامات", "Liabilities", "liability", None),
    ("21", "الالتزامات المتداولة", "Current liabilities", "liability_current", None),
    ("211", "الموردون والذمم الدائنة", "Trade payables", "liability_current", "trade_payables"),
    ("212", "دفعات مقدمة من العملاء", "Advances from customers", "liability_current", "customer_advances"),
    ("213", "ضريبة القيمة المضافة المستحقة", "VAT payable", "liability_current", "vat_payable"),
    ("214", "مصروفات مستحقة وأرصدة دائنة أخرى", "Accruals and other payables", "liability_current", "accruals"),
    ("215", "قروض قصيرة الأجل", "Short-term borrowings", "liability_current", "loans_current"),
    ("216", "الزكاة المستحقة", "Zakat payable", "liability_current", "zakat_payable"),
    ("217", "التزامات الإيجار - الجزء المتداول", "Lease liabilities, current portion", "liability_current", "lease_current"),
    ("22", "الالتزامات غير المتداولة", "Non-current liabilities", "liability_non_current", None),
    ("221", "قروض طويلة الأجل", "Long-term borrowings", "liability_non_current", "loans_non_current"),
    ("222", "منافع نهاية الخدمة للموظفين", "Employees' end-of-service benefits", "liability_non_current", "end_of_service"),
    ("223", "التزامات الإيجار - الجزء غير المتداول", "Lease liabilities, non-current portion", "liability_non_current", "lease_non_current"),
    ("3", "حقوق الملكية", "Equity", "equity", None),
    ("31", "رأس المال", "Capital", "equity", "capital"),
    ("32", "الاحتياطيات", "Reserves", "equity", "statutory_reserve"),
    ("33", "الأرباح المبقاة", "Retained earnings", "equity", "retained_earnings"),
    ("34", "جاري الشركاء", "Partners' current accounts", "equity", "partners_current"),
    ("4", "الإيرادات", "Revenue", "income", None),
    ("41", "إيرادات النشاط", "Operating revenue", "income_revenue", "revenue_gross"),
    ("42", "مردودات ومسموحات المبيعات", "Sales returns and allowances", "income_revenue_contra", "revenue_deductions"),
    ("43", "إيرادات أخرى", "Other income", "income_other", "other_income_general"),
    ("5", "المصروفات", "Expenses", "expense", None),
    ("51", "تكلفة المبيعات", "Cost of sales", "expense_cost_of_sales", "cost_of_sales_direct"),
    ("52", "مصروفات بيع وتسويق", "Selling and marketing expenses", "expense_selling", "selling_expenses"),
    ("53", "مصروفات إدارية وعمومية", "General and administrative expenses", "expense_admin", "admin_expenses"),
    ("54", "تكاليف التمويل", "Finance costs", "expense_finance", "finance_cost_paid"),
    ("55", "الزكاة وضريبة الدخل", "Zakat and income tax", "expense_zakat_tax", "zakat"),
    ("56", "مصروفات أخرى", "Other expenses", "expense_other", "other_expenses"),
]  # fmt: skip

# Wording of the class column. engine/classes.py reads every one of these back exactly.
LABELS = {
    "asset": ("أصول", "Assets"),
    "asset_current": ("أصول متداولة", "Current assets"),
    "asset_current_contra": ("أصول متداولة - حساب عكسي", "Current assets - contra"),
    "asset_non_current": ("أصول غير متداولة", "Non-current assets"),
    "asset_non_current_contra": ("أصول غير متداولة - حساب عكسي", "Non-current assets - contra"),
    "liability": ("التزامات", "Liabilities"),
    "liability_current": ("التزامات متداولة", "Current liabilities"),
    "liability_non_current": ("التزامات غير متداولة", "Non-current liabilities"),
    "equity": ("حقوق ملكية", "Equity"),
    "income": ("إيرادات", "Income"),
    "income_revenue": ("إيرادات النشاط", "Operating revenue"),
    "income_revenue_contra": ("إيرادات النشاط - حساب عكسي", "Revenue - contra"),
    "income_other": ("إيرادات أخرى", "Other income"),
    "expense": ("مصروفات", "Expenses"),
    "expense_cost_of_sales": ("تكلفة المبيعات", "Cost of sales"),
    "expense_selling": ("مصروفات بيع وتسويق", "Selling and marketing expenses"),
    "expense_admin": ("مصروفات إدارية وعمومية", "General and administrative expenses"),
    "expense_finance": ("تكاليف تمويل", "Finance costs"),
    "expense_zakat_tax": ("زكاة وضريبة دخل", "Zakat and income tax"),
    "expense_other": ("مصروفات أخرى", "Other expenses"),
}

_TEXT = {
    "ar": {
        "chart_file": "نموذج شجرة الحسابات.xlsx", "chart_sheet": "شجرة الحسابات",
        "chart_head": ("رقم الحساب", "اسم الحساب بالعربية", "اسم الحساب بالإنجليزية", "التصنيف", "بند القوائم المالية", "الحساب الرئيسي"),
        "tb_file": "نموذج ميزان المراجعة.xlsx", "tb_sheet": "ميزان المراجعة",
        "tb_head": ("رقم الحساب", "اسم الحساب", "افتتاحي مدين", "افتتاحي دائن", "حركة مدين", "حركة دائن", "ختامي مدين", "ختامي دائن"),
        "help": "طريقة التعبئة",
        "chart_help": [
            "اكتب حساباتك في الأسطر الفارغة تحت المجموعة المناسبة: رقم الحساب واسمه فقط.",
            "التصنيف وبند القوائم والحساب الرئيسي مكتوبة مسبقًا في كل سطر فارغ، فلا تحتاج إلى تعبئتها.",
            "إن كان حسابك يظهر في بند آخر من القوائم المالية، فاختره من القائمة في عمود «بند القوائم المالية».",
            "تحتاج إلى أسطر أكثر؟ انسخ سطرًا فارغًا من المجموعة نفسها ثم أدرجه تحتها.",
            "يمكنك تغيير أرقام المجموعات لتطابق أرقام نظامك، وحذف المجموعات التي لا تستخدمها.",
            "إن غيّرت اسم مجموعة، فغيّره أيضًا في عمود «الحساب الرئيسي».",
            "الأسطر التي تتركها فارغة لن تُضاف.",
            "«حساب عكسي» يعني حسابًا يُخصم من مجموعته، مثل مجمع الاستهلاك ومخصص خسائر الائتمان.",
            "الاسم بالإنجليزية اختياري.",
            "بعد التعبئة احفظ الملف، ثم ارفعه من صفحة الاستيراد واختر «شجرة حسابات».",
        ],
        "tb_help": [
            "اكتب الأرصدة أمام كل حساب. إن كانت شجرة الحسابات موجودة في البرنامج فستجد حساباتك مكتوبة هنا.",
            "يكفي أن تعبئ الرصيد الختامي وحده، أو الافتتاحي مع الحركة. وإن عبأت الثلاثة راجع البرنامج تطابقها.",
            "إن بدأت بتعبئة عمود مثل «افتتاحي مدين» فعبئ عمود «افتتاحي دائن» أيضًا.",
            "اترك الحساب الذي لا رصيد له كما هو، وسيُعامل كصفر.",
            "لا تضف سطر إجمالي، فالبرنامج يحسب الإجماليات ويتأكد أن المدين يساوي الدائن.",
            "بعد التعبئة احفظ الملف، ثم ارفعه من صفحة الاستيراد واختر «ميزان مراجعة».",
        ],
    },
    "en": {
        "chart_file": "Chart of accounts template.xlsx", "chart_sheet": "Chart of accounts",
        "chart_head": ("Account code", "Arabic name", "English name", "Account type", "Statement line", "Parent account"),
        "tb_file": "Trial balance template.xlsx", "tb_sheet": "Trial balance",
        "tb_head": ("Account code", "Account name", "Opening debit", "Opening credit", "Movement debit", "Movement credit", "Closing debit", "Closing credit"),
        "help": "How to fill it in",
        "chart_help": [
            "Write your accounts in the empty lines under the right group: only the code and a name.",
            "The type, statement line and parent account are already written on every empty line, so leave them as they are.",
            "If an account belongs on another line of the statements, choose it from the list in the “Statement line” column.",
            "Need more lines? Copy an empty line from the same group and insert it below.",
            "You can change the group codes to match your system, and delete groups you do not use.",
            "If you rename a group, change its name in the “Parent account” column too.",
            "Lines you leave empty are not added.",
            "“Contra” means an account that is deducted from its group, such as accumulated depreciation.",
            "One name, Arabic or English, is enough.",
            "Save the file, then upload it in Imports as “Chart of accounts”.",
        ],
        "tb_help": [
            "Write the balances beside each account. If the program has your chart of accounts, your accounts are already here.",
            "The closing balance alone is enough, or opening with movements. If you fill all three, the program checks that they agree.",
            "If you use a column such as “Opening debit”, use “Opening credit” as well.",
            "Leave an account without a balance as it is. It counts as zero.",
            "Do not add a total line. The program calculates totals and checks that debit equals credit.",
            "Save the file, then upload it in Imports as “Trial balance”.",
        ],
    },
}  # fmt: skip

_GREEN, _SOFT = "0F5C4A", "E6F0EC"
_LINE = Border(bottom=Side(style="thin", color="D9D6CC"))
_FONT = "Arial"


def _sheet(wb: Workbook, lang: str, title: str, head, widths, freeze: str = "C2"):
    ws = wb.active
    ws.title = title
    ws.sheet_view.rightToLeft = lang == "ar"
    ws.append(head)
    for c, width in zip(ws[1], widths, strict=True):
        c.font, c.fill = Font(name=_FONT, bold=True, color="FFFFFF"), PatternFill("solid", fgColor=_GREEN)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[c.column_letter].width = width
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = freeze
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:1"
    return ws


def _direct(ws, lang: str) -> None:
    """Lines that start with a digit or an English word still read from the right in the Arabic file."""
    if lang == "ar":
        for row in ws.iter_rows():
            for c in row:
                a = copy(c.alignment)
                a.readingOrder = 2
                c.alignment = a


def _help(wb: Workbook, lang: str, lines: list[str]) -> None:
    ws = wb.create_sheet(_TEXT[lang]["help"])
    ws.sheet_view.rightToLeft = lang == "ar"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 100
    ws.append([_TEXT[lang]["help"]])
    ws["A1"].font = Font(name=_FONT, bold=True, size=14, color=_GREEN)
    for n, line in enumerate(lines, 1):
        ws.append([f"{n}. {line}"])
        ws.cell(n + 1, 1).font = Font(name=_FONT, size=11)
        ws.cell(n + 1, 1).alignment = Alignment(wrap_text=True, vertical="center")
        ws.row_dimensions[n + 1].height = 32
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    _direct(ws, lang)


def _save(wb: Workbook) -> bytes:
    f = io.BytesIO()
    wb.save(f)
    return f.getvalue()


def chart_of_accounts(lang: str) -> tuple[str, bytes]:
    t, n = _TEXT[lang], ("ar", "en").index(lang)
    wb = Workbook()
    ws = _sheet(wb, lang, t["chart_sheet"], t["chart_head"], (16, 42, 42, 32, 44, 36))
    names = {code: (ar, en) for code, ar, en, *_ in GROUPS}
    line_name = lambda code: getattr(LINES[code], lang) if code else None
    has_groups = {code[:-1] for code, *_ in GROUPS}

    def line(code, ar, en, kind, place, parent, depth):
        ws.append([code, ar, en, LABELS[kind][n], line_name(place), names[parent][n] if parent else None])
        for c in ws[ws.max_row]:
            c.border = _LINE
            c.font = Font(name=_FONT, bold=bool(code), color="6B7280" if not code and c.column > 3 else "1D2A26")
            if code:
                c.fill = PatternFill("solid", fgColor="C9DED6" if depth == 1 else _SOFT)
        # Text cells keep leading zeros and codes such as 1.10
        ws.cell(ws.max_row, 1).number_format = "@"
        ws.cell(ws.max_row, 2).alignment = ws.cell(ws.max_row, 3).alignment = Alignment(indent=depth - 1)

    for code, ar, en, kind, place in GROUPS:
        line(code, ar, en, kind, place, code[:-1], len(code))
        if code not in has_groups:
            for _ in range(SPARE):
                line(None, None, None, kind, place, code, len(code) + 1)
    _direct(ws, lang)
    options = wb.create_sheet("_")
    options.sheet_state = "hidden"
    for col, names_ in (("D", [pair[n] for pair in LABELS.values()]), ("E", [line_name(x) for x in LINES])):
        source = "A" if col == "D" else "B"
        for r, value in enumerate(names_, 1):
            options[f"{source}{r}"] = value
        pick = DataValidation(type="list", formula1=f"_!${source}$1:${source}${len(names_)}", allow_blank=True)
        pick.add(f"{col}2:{col}{ws.max_row + 1000}")
        ws.add_data_validation(pick)
    _help(wb, lang, t["chart_help"])
    wb.move_sheet(options, 1)
    return t["chart_file"], _save(wb)


def trial_balance(lang: str, accounts: list[tuple[str, str]]) -> tuple[str, bytes]:
    """The company's own posting accounts when it has a chart, otherwise empty lines."""
    t = _TEXT[lang]
    wb = Workbook()
    ws = _sheet(wb, lang, t["tb_sheet"], t["tb_head"], (16, 42, *(17,) * 6))
    for code, name in accounts or [(None, None)] * 200:
        ws.append([code, name])
        for c in ws[ws.max_row]:
            c.border, c.font = _LINE, Font(name=_FONT)
        for c in range(3, 9):
            ws.cell(ws.max_row, c).number_format = "#,##0.00"
            ws.cell(ws.max_row, c).fill = PatternFill("solid", fgColor=_SOFT if c in (5, 6) else "FFFFFF")
        ws.cell(ws.max_row, 1).number_format = "@"
        # Names come from imported files: keep one that starts with "=" as text
        for c in ws[ws.max_row][:2]:
            if c.value is not None:
                c.data_type = "s"
    _direct(ws, lang)
    _help(wb, lang, t["tb_help"])
    return t["tb_file"], _save(wb)


_PARTNERS = {
    "ar": {
        "customer_balances": ("نموذج أرصدة العملاء.xlsx", "أرصدة العملاء", "اسم العميل"),
        "supplier_balances": ("نموذج أرصدة الموردين.xlsx", "أرصدة الموردين", "اسم المورد"),
        "head": ("رصيد مدين", "رصيد دائن"),
        "help": [
            "اكتب كل اسم في سطر، ورصيده في نهاية الفترة في عمود واحد: مدين أو دائن.",
            "العميل المدين هو من عليه مبلغ لشركتك، والعميل الدائن هو من دفع أكثر مما عليه.",
            "المورد الدائن هو من له مبلغ على شركتك، والمورد المدين هو من دفعت له مقدمًا.",
            "لا تضف سطر إجمالي، فالبرنامج يحسبه ويقارنه بميزان المراجعة.",
            "بعد التعبئة احفظ الملف، ثم ارفعه من صفحة الاستيراد واختر النوع نفسه.",
        ],
    },
    "en": {
        "customer_balances": ("Customer balances template.xlsx", "Customer balances", "Customer name"),
        "supplier_balances": ("Supplier balances template.xlsx", "Supplier balances", "Supplier name"),
        "head": ("Debit balance", "Credit balance"),
        "help": [
            "Write each name on its own line, with its balance at the end of the period in one column: debit or credit.",
            "A customer with a debit balance owes your company. A credit balance means the customer paid more than was due.",
            "A supplier with a credit balance is owed by your company. A debit balance means you paid in advance.",
            "Do not add a total line. The program calculates it and compares it with the trial balance.",
            "Save the file, then upload it in Imports with the same data type.",
        ],
    },
}  # fmt: skip


_AGEING = {
    "ar": {
        "file": "نموذج أعمار ديون العملاء.xlsx", "title": "أعمار الديون",
        "head": ("اسم العميل", "غير مستحق", "1-30", "31-60", "61-90", "91-120", "أكثر من 120", "الإجمالي"),
        "help": [
            "اكتب كل عميل في سطر، ووزّع رصيده على الأعمدة حسب عدد أيام التأخر عن موعد السداد.",
            "«غير مستحق» هو ما لم يحن موعد سداده بعد. وما دُفع زيادة يُكتب بالسالب.",
            "يمكنك تغيير عدد الأيام في العناوين، بشرط أن تتابع الأعمدة بلا فجوات.",
            "عمود الإجمالي يُحسب وحده، ومجموعه يجب أن يساوي رصيد العملاء في ميزان المراجعة للتاريخ نفسه.",
            "بعد التعبئة احفظ الملف، ثم ارفعه من صفحة الاستيراد واختر «أعمار ديون العملاء».",
        ],
    },
    "en": {
        "file": "Customer ageing template.xlsx", "title": "Customer ageing",
        "head": ("Customer name", "Not due", "1-30", "31-60", "61-90", "91-120", "Over 120", "Total"),
        "help": [
            "Write each customer on its own line, with the balance spread over the columns by the number of days overdue.",
            "“Not due” is what is not payable yet. Write what was paid in excess as a negative amount.",
            "You may change the days in the titles, as long as the columns follow each other without gaps.",
            "The total is calculated for you. Its sum should equal customers in the trial balance of the same date.",
            "Save the file, then upload it in Imports and choose “Customer ageing”.",
        ],
    },
}  # fmt: skip


def customer_ageing(lang: str) -> tuple[str, bytes]:
    a = _AGEING[lang]
    wb = Workbook()
    ws = _sheet(wb, lang, a["title"], a["head"], (52, *(18,) * 7), freeze="B2")
    for n in range(2, 502):
        for c in range(1, 9):
            ws.cell(n, c).border, ws.cell(n, c).font = _LINE, Font(name=_FONT)
            if c > 1:
                ws.cell(n, c).number_format = "#,##0.00"
        ws.cell(n, 8, f'=IF(A{n}="","",SUM(B{n}:G{n}))')
    _direct(ws, lang)
    _help(wb, lang, a["help"])
    return a["file"], _save(wb)


def partner_balances(lang: str, kind: str) -> tuple[str, bytes]:
    file, title, name = _PARTNERS[lang][kind]
    wb = Workbook()
    ws = _sheet(wb, lang, title, (name, *_PARTNERS[lang]["head"]), (52, 20, 20), freeze="B2")
    for _ in range(300):
        ws.append([None, None, None])
        n = ws.max_row
        for c in (1, 2, 3):
            ws.cell(n, c).border, ws.cell(n, c).font = _LINE, Font(name=_FONT)
            if c > 1:
                ws.cell(n, c).number_format = "#,##0.00"
    _direct(ws, lang)
    _help(wb, lang, _PARTNERS[lang]["help"])
    return file, _save(wb)
