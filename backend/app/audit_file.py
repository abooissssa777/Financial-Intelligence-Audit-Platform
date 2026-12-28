"""The financial statements as an auditor's working file.

The trial balance, with the statement line of each account, is the only place that holds account figures. Statements and
notes are live formulas over it, so any figure can be followed to its accounts, and an adjustment typed beside an
account reaches every statement. Amounts that no account shows by itself stand in one sheet that the formulas also read.
Every formula carries the figure the program calculated; tests recalculate the file and compare the two.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from openpyxl.styles import Alignment, Border, Font, PatternFill
from openpyxl.utils import get_column_letter

from .brand import Brand
from .doubtful_file import _T as _DAYS
from .doubtful_file import band_name
from .engine import statements as st
from .engine.lines import LINES, face_title
from .engine.partners import OPPOSITE
from .reporting import DAY, Books, Columns
from .statement_file import _AMOUNT, _DOUBLE, _FONT, _KINDS, _THIN, _Book, _money

ZERO = Decimal(0)
_NOTE, _INPUT = "1F5FA8", "FFF8DC"  # a link, and a cell the auditor may fill

_T = {
    "ar": {
        "index": "الفهرس", "tb": "ميزان المراجعة", "moves": "تسويات العرض", "position_notes": "إيضاحات المركز المالي", "profit_notes": "إيضاحات الربح والخسارة", "ageing": "أعمار ديون العملاء", "missing": "إيضاحات مطلوبة",
        "index_title": "ملف القوائم المالية والمراجعة", "index_sub": "اضغط على اسم الورقة لفتحها", "index_head": ("الورقة", "ما فيها"),
        "about": {
            "tb": "كل الحسابات بأرصدتها، والبند الذي يدخل فيه كل حساب، وعمودان فارغان لتسويات المراجع", "moves": "مبالغ لا تظهر في حساب مستقل: العملاء الدائنون والموردون المدينون والأجزاء المتداولة والتوضيحات",
            "position": "كل رقم معادلة تجمع حساباته من ميزان المراجعة", "profit": "كل رقم معادلة تجمع حساباته من ميزان المراجعة", "comprehensive": "من قائمة الربح أو الخسارة والميزان", "equity": "من الميزان وتسويات العرض",
            "cash_flows": "الطريقة غير المباشرة، وبجانب كل رقم كيف حُسب", "position_notes": "حسابات كل بند في المركز المالي وحركتها", "profit_notes": "حسابات كل بند من الإيرادات والتكاليف والمصروفات",
            "partners": "أسماء العملاء الدائنين والموردين المدينين", "ageing": "أرصدة العملاء حسب أيام التأخر، والمخصص المحسوب لكل فئة", "missing": "إيضاحات لا تكفي بيانات الميزان لإعدادها", "issues": "نقاط تحتاج إلى مراجعة",
        },
        "checks": "المطابقات", "check_head": ("المطابقة", "الأول", "الثاني", "النتيجة"),
        "c_tb": "ميزان المراجعة: مجموع الأرصدة الختامية يساوي صفرًا", "c_moves": "ميزان المراجعة: الحركة المدينة تساوي الدائنة", "c_adjust": "تسويات المراجع: المدين يساوي الدائن", "c_present": "تسويات العرض: لا تغيّر إجمالي الميزان",
        "c_position": "إجمالي الأصول يساوي حقوق الملكية والالتزامات", "c_profit": "صافي الربح يساوي حسابات الإيرادات والمصروفات في الميزان", "c_equity": "حقوق الملكية في القائمتين", "c_cash": "النقد في التدفقات النقدية وفي المركز المالي", "c_notes": "إيضاحات لا تطابق القوائم (العدد)",
        "tb_sub": "المدين موجب والدائن سالب. لمعرفة حسابات أي رقم، صفِّ عمود «البند في القائمة». وللحركة وبقية الأعمدة اضغط علامة + فوق الأعمدة", "name": "اسم الحساب", "code": "رقم الحساب", "statement": "القائمة", "face": "البند في القائمة", "line": "التصنيف التفصيلي", "note": "إيضاح",
        "balance": "رصيد {day}", "debit": "حركة مدينة\nحتى {day}", "credit": "حركة دائنة\nحتى {day}", "adj_debit": "تسوية المراجع\nمدين", "adj_credit": "تسوية المراجع\nدائن", "adjusted": "الرصيد بعد التسوية\n{day}", "change": "التغير\nحتى {day}", "adj": "تسوية المراجع",
        "moves_sub": "تنقل المبلغ من بند إلى آخر في العرض فقط، ولا تغيّر رصيد أي حساب. المدين موجب والدائن سالب", "item": "البيان", "why": "السبب أو المصدر", "answers": "مبالغ أدخلها المستخدم وتدخل في التدفقات النقدية وحقوق الملكية", "none_moves": "لا توجد تسويات عرض",
        "from": "من", "to": "إلى", "unclosed": "ربح السنة السابقة الذي لم يُقفل بعد", "source": "من ورقة «{sheet}»",
        "tb_note": "كل رقم مجموع حساباته في ورقة «ميزان المراجعة» التي تحمل اسم البند نفسه، مع ورقة «تسويات العرض»", "how": "كيف حُسب الرقم",
        "h_change": "تغير رصيد", "h_result": "مبلغ الفترة", "h_credit": "الحركة الدائنة", "h_debit": "الحركة المدينة", "h_start": "الرصيد في بداية الفترة", "h_figure": "من قائمة الربح أو الخسارة", "h_entry": "من تسويات العرض", "h_sum": "رصيد البداية + صافي التغير",
        "notes_sub": "المدين موجب والدائن سالب، كما في الميزان. كل سطر مرتبط بحسابه", "in_statement": "الرقم في القائمة", "agrees": "المطابقة", "back": "رجوع إلى القائمة", "amount": "مبلغ الفترة\nحتى {day}",
        "ageing_sub": "من كشف أعمار الديون المستورد. المخصص من صفحة «الديون المشكوك فيها» في البرنامج", "ageing_head": ("أيام التأخر", "المستحق {day}", "نسبة الخسارة %", "المخصص"), "ageing_own": "عملاء بنسبة خاصة", "ageing_credit": "عملاء أرصدتهم دائنة", "ageing_net": "صافي أرصدة العملاء", "ageing_tb": "رصيد العملاء في ميزان المراجعة", "ageing_wait": "لم يكتمل احتساب المخصص في البرنامج، فلم تُعرض النسب",
        "ageing_booked": "المخصص المسجل في ميزان المراجعة", "missing_sub": "لا يخمّنها البرنامج. اكتبها في العمود الأخير أو أرفقها", "missing_head": ("الإيضاح", "ما ينقصه", "اكتبه هنا"),
    },
    "en": {
        "index": "Index", "tb": "Trial balance", "moves": "Presentation entries", "position_notes": "Notes - position", "profit_notes": "Notes - profit or loss", "ageing": "Ageing of receivables", "missing": "Notes to complete",
        "index_title": "Financial statements and audit file", "index_sub": "Click a sheet's name to open it", "index_head": ("Sheet", "What it holds"),
        "about": {
            "tb": "Every account with its balances and the line it belongs to, and two empty columns for the auditor's adjustments", "moves": "Amounts no account shows by itself: customers in credit, suppliers in debit, current parts and explanations",
            "position": "Each figure is a formula adding up its accounts in the trial balance", "profit": "Each figure is a formula adding up its accounts in the trial balance", "comprehensive": "From profit or loss and the trial balance", "equity": "From the trial balance and presentation entries",
            "cash_flows": "Indirect method, with how each figure is worked out beside it", "position_notes": "The accounts of each line of the position and their movement", "profit_notes": "The accounts of each line of revenue, costs and expenses",
            "partners": "Names of customers in credit and suppliers in debit", "ageing": "Customer balances by days overdue, and the allowance worked out for each band", "missing": "Notes the trial balance cannot fill", "issues": "Points that need review",
        },
        "checks": "Checks", "check_head": ("Check", "First", "Second", "Result"),
        "c_tb": "Trial balance: closing balances add up to zero", "c_moves": "Trial balance: debits equal credits", "c_adjust": "Auditor's adjustments: debits equal credits", "c_present": "Presentation entries leave the total unchanged",
        "c_position": "Total assets equal equity and liabilities", "c_profit": "Net profit equals the income and expense accounts", "c_equity": "Equity on both statements", "c_cash": "Cash in the cash flows and in the position", "c_notes": "Notes that differ from the statements (count)",
        "tb_sub": "Debit is positive and credit negative. To see the accounts of any figure, filter “Statement line”. For movements and the other columns, press + above the columns", "name": "Account name", "code": "Account code", "statement": "Statement", "face": "Statement line", "line": "Detailed class", "note": "Note",
        "balance": "Balance {day}", "debit": "Debits\nto {day}", "credit": "Credits\nto {day}", "adj_debit": "Auditor's adjustment\ndebit", "adj_credit": "Auditor's adjustment\ncredit", "adjusted": "Adjusted balance\n{day}", "change": "Change\nto {day}", "adj": "Auditor's adjustment",
        "moves_sub": "These move amounts between lines for presentation only and change no account balance. Debit is positive and credit negative", "item": "Item", "why": "Reason or source", "answers": "Amounts given by users, for the cash flows and changes in equity", "none_moves": "No presentation entries",
        "from": "From", "to": "To", "unclosed": "Last year's profit, not closed yet", "source": "From the “{sheet}” sheet",
        "tb_note": "Each figure adds up the accounts that carry the same line name in “Trial balance”, with “Presentation entries”", "how": "How it is worked out",
        "h_change": "Change in", "h_result": "Amount of the period", "h_credit": "Credits in", "h_debit": "Debits in", "h_start": "Balance at the start", "h_figure": "From profit or loss", "h_entry": "From presentation entries", "h_sum": "Opening cash + net change",
        "notes_sub": "Debit is positive and credit negative, as in the trial balance. Each row is linked to its account", "in_statement": "Figure in the statement", "agrees": "Check", "back": "Back to the statement", "amount": "Amount of the period\nto {day}",
        "ageing_sub": "From the imported ageing. The allowance is from “Doubtful debts” in the program", "ageing_head": ("Days overdue", "Owed {day}", "Loss rate %", "Allowance"), "ageing_own": "Customers with a rate of their own", "ageing_credit": "Customers in credit", "ageing_net": "Net customer balances", "ageing_tb": "Customers in the trial balance", "ageing_wait": "The allowance is not worked out in the program yet, so no rates are shown",
        "ageing_booked": "Allowance in the trial balance", "missing_sub": "The program does not guess these. Write them in the last column or attach them", "missing_head": ("Note", "What it needs", "Write it here"),
    },
}  # fmt: skip

# Notes a trial balance cannot fill: the lines that call for each one (none: always), its title and what it needs
_MISSING = [
    ((), ("معلومات عن الشركة ونشاطها", "The company and its activities"), ("الشكل النظامي والسجل التجاري والنشاط والعنوان", "Legal form, registration, activities and address")),
    ((), ("السياسات المحاسبية والتقديرات المهمة", "Accounting policies and key estimates"), ("أسس الإعداد، والأعمار الإنتاجية، وطريقة تقييم المخزون، وإثبات الإيراد", "Basis of preparation, useful lives, inventory method and revenue recognition")),
    (("ppe_cost",), ("الأصول الثابتة حسب الفئة", "Property, plant and equipment by class"), ("مجمع استهلاك كل فئة من سجل الأصول، وفصل الإضافات عن التحويلات والاستبعادات", "Depreciation of each class from the asset register, and additions apart from transfers and disposals")),
    (("receivables_gross",), ("أعمار ديون العملاء", "Ageing of trade receivables"), ("كشف أعمار الذمم ونسب خسائر الائتمان المتوقعة", "Ageing report and expected credit loss rates")),
    (("inventory_cost", "cost_of_sales_direct"), ("تحليل تكلفة المبيعات", "Analysis of cost of sales"), ("المشتريات والتكاليف المحملة على المخزون خلال الفترة، من دفتر الأستاذ", "Purchases and costs taken to inventory in the period, from the general ledger")),
    (("biological_current", "biological_non_current"), ("الأصول الحيوية", "Biological assets"), ("الأعداد وأسس القياس والتغير في القيمة العادلة", "Quantities, measurement basis and changes in fair value")),
    (("due_from_related", "due_to_related", "partners_current"), ("معاملات الأطراف ذات العلاقة", "Related party transactions"), ("طبيعة العلاقة ومبالغ المعاملات وشروطها ومزايا الإدارة العليا", "Relationships, amounts and terms of transactions, and key management pay")),
    (("lease_current", "lease_non_current"), ("استحقاقات التزامات الإيجار", "Maturity of lease liabilities"), ("جدول الدفعات حسب السنوات ومعدل الخصم", "Payments by year and the discount rate")),
    (("loans_current", "loans_non_current"), ("شروط القروض", "Terms of loans"), ("البنوك والفائدة والضمانات وجدول السداد", "Lenders, rates, security and repayment schedule")),
    (("end_of_service",), ("منافع الموظفين", "Employee benefits"), ("الافتراضات الاكتوارية وتحليل الحركة", "Actuarial assumptions and analysis of the movement")),
    (("zakat", "zakat_payable"), ("الوعاء الزكوي وموقف الربوط", "Zakat base and assessments"), ("حساب الوعاء والإقرارات والربوط المفتوحة", "Zakat base, returns filed and open assessments")),
    (("capital",), ("رأس المال", "Share capital"), ("أسماء الشركاء وعدد الحصص ونسبة كل شريك", "Partners, number of shares and holdings")),
    ((), ("المصروفات حسب طبيعتها", "Expenses by nature"), ("إجمالي تكاليف الموظفين الموزعة على التكلفة والبيع والإدارة", "Total staff costs across cost of sales, selling and administration")),
    ((), ("الأدوات المالية وإدارة المخاطر", "Financial instruments and risk"), ("مخاطر الائتمان والسيولة والسوق والقيمة العادلة", "Credit, liquidity and market risk, and fair values")),
    ((), ("الارتباطات والالتزامات المحتملة", "Commitments and contingencies"), ("خطابات الضمان والقضايا والعقود الرأسمالية", "Guarantees, litigation and capital commitments")),
    ((), ("الأحداث اللاحقة واعتماد القوائم", "Later events and approval"), ("ما حدث بعد نهاية الفترة وتاريخ الاعتماد", "Events after the period and the date of approval")),
]  # fmt: skip


@dataclass
class _Side:
    """Where one period stands on the trial balance and the presentation entries: the letters of its columns."""

    p: st.Period
    last: date
    start: str | None = None
    debit: str | None = None
    credit: str | None = None
    end: str = ""  # after the auditor's adjustments, for the current period
    change: str | None = None


class _File(_Book):
    def __init__(self, books: Books, c: Columns, report: dict, lang: str, brand: Brand):
        super().__init__(books.company, report, lang, brand)
        self.books, self.c, self.a = books, c, _T[lang]
        self.at: dict[tuple[str, str], tuple[str, int]] = {}  # (statement, row key) -> sheet and row
        self.notes: dict[str, int] = {}  # statement line -> the number of its note
        self.note_at: dict[str, tuple[str, int]] = {}
        self.tb_row: dict[str, int] = {}
        self.answers: dict[tuple[str, str | None], int] = {}  # (kind, line) -> row on the presentation entries
        self.differs: list[str] = []  # cells of the notes that say whether each agrees
        self.lay_out()

    # ---- where things are

    def lay_out(self) -> None:
        """Give each balance and movement a column of the trial balance. The presentation entries use the same letters."""
        c, self.heads, self.cols = self.c, [], {}
        day = lambda x: str(x)

        def add(key: str, head: str, on: date | None = None) -> str:
            self.heads.append((key, self.a[head].format(day=day(on)) if on else self.a[head]))
            return get_column_letter(6 + len(self.heads))

        self.sides: list[_Side] = []
        end, start = self.report["end"], self.report["start"]
        spans = [(c.now, start, end), (c.before, *(self.report["statements"]["cash_flows"]["columns"][1][k] for k in ("start", "end")))]
        for n, (p, first, last) in enumerate(spans):
            if p is None:
                continue
            side = _Side(p, last)
            if p.start:
                side.start = add(f"start{n}", "balance", first - DAY)
                self.cols[id(p.start)] = side.start
            if p.movements is not None:
                side.debit, side.credit = add(f"debit{n}", "debit", last), add(f"credit{n}", "credit", last)
            side.end = add(f"end{n}", "balance", last)
            if n == 0:
                self.closing = side.end
                self.adjust = add("adj_debit", "adj_debit"), add("adj_credit", "adj_credit")
                side.end = add("adjusted", "adjusted", last)
            self.cols[id(p.end)] = side.end
            if p.start:
                side.change = add(f"change{n}", "change", last)
            self.sides.append(side)
        if c.other and id(c.other) not in self.cols:
            self.cols[id(c.other)] = add("other", "balance", c.other_day)
        self.last_column = 6 + len(self.heads)
        # What a reader needs at first sight. The rest is one click away, because the statements are calculated from it
        self.shown = {self.closing, *self.adjust, self.sides[0].end} | ({self.cols[id(c.other)]} if c.other else set())

    def fold(self, ws, shown: set[str]) -> None:
        """Fold the amount columns that are not in `shown` behind the "+" above the column that follows them."""
        folded = False
        for n in range(7, self.last_column + 2):
            column = ws.column_dimensions[get_column_letter(n)]
            if n <= self.last_column and get_column_letter(n) not in shown:
                column.outlineLevel, column.hidden, folded = 1, True, True
            elif folded:
                column.collapsed, folded = True, False
                if n > self.last_column:
                    column.width = 4

    def side(self, p: st.Period) -> _Side:
        """The columns of a period. The year to date shares its end with the period, and needs nothing else."""
        return next((s for s in self.sides if s.p is p), None) or _Side(p, self.report["end"], end=self.sides[0].end)

    def name(self, a) -> str:
        return (a.name_ar or a.name_en) if self.lang == "ar" else (a.name_en or a.name_ar)

    def face(self, line: str) -> str:
        return face_title(LINES[line].face)[self.n]

    def statement_of(self, line: str) -> str:
        return "profit" if LINES[line].block == "profit_or_loss" else "position"

    def value(self, ws, ref: str) -> Decimal:
        """What a cell shows, whether it is typed or calculated."""
        v = self.results.get((ws.title, ref), ws[ref].value)
        return v if isinstance(v, Decimal) else ZERO

    def cell(self, ws, r: int, letter: str, text: str, value: Decimal, bold: bool = False) -> None:
        self.formula(ws, r, ws[f"{letter}1"].column, text, value, bold)

    def add_up(self, ws, r: int, letters, first: int, bold: bool = True) -> None:
        for x in letters:
            self.cell(ws, r, x, f"=SUM({x}{first}:{x}{r - 1})", sum((self.value(ws, f"{x}{n}") for n in range(first, r)), ZERO), bold)
            ws[f"{x}{r}"].border = Border(top=_THIN)

    def link(self, cell, sheet: str, row: int, look: bool = True) -> None:
        cell.hyperlink = f"#'{sheet}'!A{row}"
        if look:
            cell.font = Font(name=_FONT, size=cell.font.size or 11, bold=cell.font.bold, color=_NOTE, underline="single")

    # ---- the trial balance

    def trial_balance(self) -> None:
        m, balances = self.books.mapping, {}
        for s in (x for side in self.sides for x in (side.p.start, side.p.end)):
            if s:
                balances[self.cols[id(s)]] = s.accounts
        if self.c.other:
            balances.setdefault(self.cols[id(self.c.other)], self.c.other.accounts)
        moves = [side.p.movements or {} for side in self.sides]
        shown = {a for x in balances.values() for a, v in x.items() if v} | {a for x in moves for a, v in x.items() if any(v)}
        # Notes are numbered in the order of the statements
        used = {LINES[m[a]].face for a in shown} | {LINES[x].face for s in self.snapshots() for e in s.reclasses for x in (e.from_line, e.to_line)}
        for face in dict.fromkeys(x.face for x in LINES.values()):
            if face in used:
                self.notes[face] = len(self.notes) + 1

        ws = self.sheet(self.a["tb"], self.a["tb"], self.a["tb_sub"], (46, 13, 18, 38, 44, 9, *(18,) * len(self.heads)), wide=True, exact=True)
        r = top = self.head(ws, [*(self.a[k] for k in ("name", "code", "statement", "face", "line", "note")), *(h for _, h in self.heads)])
        ws.row_dimensions[r].height = 46
        first = r + 1
        for a in sorted(shown, key=lambda a: self.books.accounts[a].code):
            r += 1
            x, line = self.books.accounts[a], m[a]
            self.tb_row[a] = r
            for col, v in enumerate((self.name(x), x.code, self.t["sheets"][self.statement_of(line)], self.face(line), self.line(line)), 1):
                self.text(ws, r, col, v)
            self.text(ws, r, 6, None)
            ws.cell(r, 6, self.notes[LINES[line].face]).alignment = Alignment(horizontal="center")
            for side in self.sides:
                if side.start:
                    self.put(ws, r, side.start, side.p.start.accounts.get(a, ZERO))
                if side.debit:
                    debit, credit = side.p.movements.get(a, (ZERO, ZERO))
                    self.put(ws, r, side.debit, debit)
                    self.put(ws, r, side.credit, credit)
                closing = side.p.end.accounts.get(a, ZERO)
                if side is self.sides[0]:
                    self.put(ws, r, self.closing, closing)
                    for x in self.adjust:
                        self.put(ws, r, x, None)
                        ws[f"{x}{r}"].fill = PatternFill("solid", fgColor=_INPUT)
                    self.cell(ws, r, side.end, f"={self.closing}{r}+{self.adjust[0]}{r}-{self.adjust[1]}{r}", closing)
                else:
                    self.put(ws, r, side.end, closing)
                if side.change:
                    self.cell(ws, r, side.change, f"={side.end}{r}-{side.start}{r}", closing - side.p.start.accounts.get(a, ZERO))
            if self.heads[-1][0] == "other":
                self.put(ws, r, self.cols[id(self.c.other)], self.c.other.accounts.get(a, ZERO))
        self.tb = ws
        self.tb_range = first, r
        self.fold(ws, self.shown)
        self.text(ws, r + 1, 1, self.t["total"], bold=True)
        self.add_up(ws, r + 1, [get_column_letter(n) for n in range(7, self.last_column + 1)], first)
        ws.auto_filter.ref = f"A{top}:{get_column_letter(self.last_column)}{r}"
        self.tb_lines = {m[a] for a in shown}

    def put(self, ws, r: int, letter: str, value: Decimal | None) -> None:
        self.exact(ws, r, ws[f"{letter}1"].column, value)

    def snapshots(self) -> list[st.Snapshot]:
        found = [s for side in self.sides for s in (side.p.start, side.p.end) if s] + ([self.c.other] if self.c.other else [])
        return list({id(s): s for s in found}.values())

    # ---- what no account shows by itself

    def partners(self) -> dict[str, tuple[int, int]]:
        """Customers in credit and suppliers in debit by name, at the end of the period. Returns the rows of each list."""
        end, out = self.report["end"], {}
        shown = [k for k in OPPOSITE if any(x["kind"] == k for x in self.report["partner_splits"])]
        if not shown:
            return out
        ws = self.sheet(self.t["partners"], self.t["partners"], self.t["as_at"].format(**self.report), (56, 24, 40), exact=True)
        for kind in shown:
            ws.append([])
            self.text(ws, ws.max_row + 1, 1, self.t[kind], bold=True)
            r = self.head(ws, self.t["partner_head"])
            first = r + 1
            for name, balance, _ in self.books.partners[kind, end].lines:
                if self.books.is_opposite(kind, balance):
                    r += 1
                    self.text(ws, r, 1, name)
                    self.put(ws, r, "B", balance)
                    self.text(ws, r, 3, self.line(self.books.placements.get((kind, name), OPPOSITE[kind][0])))
            out[kind] = first, r
            self.text(ws, r + 1, 1, self.t["total"], bold=True)
            self.add_up(ws, r + 1, "B", first)
        ws.freeze_panes = None
        return out

    def moves(self, named: dict[str, tuple[int, int]]) -> None:
        ws = self.sheet(self.a["moves"], self.a["moves"], self.a["moves_sub"], (60, 30, 18, 38, 44, 9, *(18,) * len(self.heads)), wide=True, exact=True)
        titles = [self.a["item"], self.a["why"], self.a["statement"], self.a["face"], self.a["line"], self.a["note"], *(h for _, h in self.heads)]
        r = self.head(ws, titles)
        ws.row_dimensions[r].height = 46
        self.mv = ws
        first = r + 1
        self.mv_lines: set[str] = set()
        entries = {str(e.id): e for e in self.books.entries}
        ends = {self.cols[id(s)]: s for s in self.snapshots()}

        def line_cells(r: int, title: str, why: str, line: str) -> None:
            self.mv_lines.add(line)
            for col, v in enumerate((title, why, self.t["sheets"][self.statement_of(line)], self.face(line), self.line(line)), 1):
                self.text(ws, r, col, v)
            self.text(ws, r, 6, None)
            ws.cell(r, 6, self.notes[LINES[line].face]).alignment = Alignment(horizontal="center")

        def changes(r: int, kind: str) -> None:
            for side in self.sides:
                if side.change:
                    # A split that only one of the two dates has is no movement of cash
                    both = kind not in OPPOSITE or all(any(e.kind == kind for e in s.reclasses) for s in (side.p.start, side.p.end))
                    value = self.value(ws, f"{side.end}{r}") - self.value(ws, f"{side.start}{r}")
                    self.cell(ws, r, side.change, f"={side.end}{r}-{side.start}{r}" if both else "=0", value if both else ZERO)

        # One pair of rows for each move, over all the dates it exists at
        for e_id in dict.fromkeys(e.id for s in ends.values() for e in s.reclasses):
            at = {x: e for x, s in ends.items() for e in s.reclasses if e.id == e_id}
            e = next(iter(at.values()))
            if not any(x.amount for x in at.values()):
                continue
            kind, _, _ = e_id.partition(":")
            if kind in OPPOSITE:
                title, why = self.t[kind], self.t["partners"]
            else:
                title, why = _KINDS[entries[e_id].kind][self.n], entries[e_id].reason
            line_cells(r + 1, f"{title} - {self.a['from']}", why, e.from_line)
            line_cells(r + 2, f"{title} - {self.a['to']}", why, e.to_line)
            for x, found in at.items():
                if x == self.sides[0].end and kind in named:
                    a, b = named[kind]
                    sheet = f"'{self.t['partners']}'!"
                    text = f'=SUMIFS({sheet}$B${a}:$B${b},{sheet}$C${a}:$C${b},$E{r + 2})'
                    self.cell(ws, r + 2, x, text, found.amount)
                else:
                    self.put(ws, r + 2, x, found.amount)
                self.cell(ws, r + 1, x, f"=-{x}{r + 2}", -found.amount)
            changes(r + 1, kind)
            changes(r + 2, kind)
            r += 2
        # Income and expenses of a finished year that the opening balances still carry
        carried = {x: s for x, s in ends.items() if s.closes_year and self.books.has_profit(s.accounts)}
        if carried:
            r += 1
            line_cells(r, self.a["unclosed"], self.a["source"].format(sheet=self.a["tb"]), "retained_earnings")
            for x, s in carried.items():
                total = sum((v for a, v in s.accounts.items() if v and self.statement_of(self.books.mapping[a]) == "profit"), ZERO)
                self.cell(ws, r, x, "=" + self.profit_accounts(x), total)
            changes(r, "")
        self.mv_range = (first, r) if r >= first else None
        if self.mv_range is None:
            r += 1
            self.text(ws, r, 1, self.a["none_moves"])

        # What users said about the period itself, one row for each kind and line
        found = [(n, e) for n, side in enumerate(self.sides) if side.change for e in side.p.entries]
        if found:
            r += 2
            self.text(ws, r, 1, self.a["answers"], bold=True)
        for kind, line in dict.fromkeys((e.kind, e.from_line) for _, e in found):
            r += 1
            self.answers[kind, line] = r
            mine = [(n, e) for n, e in found if (e.kind, e.from_line) == (kind, line)]
            self.text(ws, r, 1, _KINDS[kind][self.n])
            self.text(ws, r, 2, "؛ ".join(dict.fromkeys(entries[e.id].reason for _, e in mine)))
            self.text(ws, r, 5, line and self.line(line))
            for n, side in enumerate(self.sides):
                amounts = [e.amount for k, e in mine if k == n]
                if not amounts:
                    continue
                if kind in st.OWED_KINDS:  # what was owed at both dates, and the change between them
                    of = lambda sign, amounts=amounts: sum((v for v in amounts if v * sign > 0), ZERO)
                    self.put(ws, r, side.end, of(1))
                    self.put(ws, r, side.start, -of(-1))
                    self.cell(ws, r, side.change, f"={side.end}{r}-{side.start}{r}", sum(amounts, ZERO))
                else:
                    self.put(ws, r, side.change, sum(amounts, ZERO))
        self.fold(ws, self.shown - {self.closing, *self.adjust})
        ws.freeze_panes = None

    # ---- turning a figure into a formula

    def sum_of(self, letter: str, by: str, what: str, where: str = "tb") -> str:
        """The accounts, or the presentation entries, whose column `by` says `what`."""
        first, last = self.tb_range if where == "tb" else self.mv_range
        sheet = f"'{self.a[where]}'!"
        return f"SUMIFS({sheet}${letter}${first}:${letter}${last},{sheet}${by}${first}:${by}${last},{what})"

    def profit_accounts(self, letter: str) -> str:
        return self.sum_of(letter, "C", f'"{self.t["sheets"]["profit"]}"')

    def compile(self, p: st.Period, parts: list[st.Part], figures: dict[str, str], face: str | None = None) -> str:
        """The parts of a figure as an Excel formula. `face`: the cell with the name of the line all of them belong to."""
        side, terms = self.side(p), []
        letters: dict[tuple[str, str], int] = {}  # (column, line) -> sign
        wanted = {(x.source, x.key): x.sign for x in parts if x.source in ("end", "start")}
        for x in parts:
            if x.source in ("end", "start"):
                other = wanted.get(("start" if x.source == "end" else "end", x.key))
                if other == -x.sign:  # both dates: the change between them
                    if x.source == "end":
                        letters[side.change, x.key] = x.sign
                    continue
                letters[self.cols[id(p.end if x.source == "end" else p.start)], x.key] = x.sign
            elif x.source in ("debit", "credit"):
                letters[side.debit if x.source == "debit" else side.credit, x.key] = x.sign
            elif x.source == "result":  # credit-positive, while the books are debit-positive
                letters[side.end if p.start_is_year_start else side.change, x.key] = -x.sign
            elif x.source == "figure":
                terms.append(("+" if x.sign > 0 else "-", figures[x.key]))
            else:
                rows = [r for (kind, line), r in self.answers.items() if kind == x.key and x.line in (None, line) and side.change]
                terms += [("+" if x.sign > 0 else "-", f"'{self.a['moves']}'!{side.change}{r}") for r in rows]
        if face:
            found = {(col, sign) for (col, _), sign in letters.items()}
            assert len(found) == 1, parts
            col, sign = found.pop()
            mark = "+" if sign > 0 else "-"
            lines = {x.key for x in parts}
            terms += [(mark, self.sum_of(col, "D", face, where)) for where, has in (("tb", self.tb_lines), ("moves", self.mv_lines)) if lines & has]
        else:
            for (col, line), sign in letters.items():
                mark = "+" if sign > 0 else "-"
                name = f'"{self.line(line)}"'
                if line in self.tb_lines:
                    terms.append((mark, self.sum_of(col, "E", name)))
                if line in self.mv_lines and self.mv_range and col not in (side.debit, side.credit):
                    terms.append((mark, self.sum_of(col, "E", name, "moves")))
        text = "".join(mark + x for mark, x in terms)
        return "=" + (text.removeprefix("+") or "0")

    def how(self, parts: list[st.Part]) -> str:
        """The same in words, for the cash flows."""
        by: dict[str, list[str]] = defaultdict(list)
        ends = {x.key for x in parts if x.source == "end"}
        for x in parts:
            if x.source == "figure":
                by["figure"].append("")
            elif x.source == "entry":
                if any(k == x.key and x.line in (None, line) for k, line in self.answers):
                    by["entry"].append(_KINDS[x.key][self.n])
            elif x.key in self.tb_lines | self.mv_lines:
                by["start" if x.source == "start" and x.key not in ends else "change" if x.source in ("end", "start") else x.source].append(self.line(x.key))
        glue = "، " if self.lang == "ar" else ", "
        return " + ".join(self.a[f"h_{k}"] + (f": {glue.join(dict.fromkeys(v))}" if any(v) else "") for k, v in by.items())

    # ---- the statements

    def show(self, ws, r: int, letter: str, text: str, value: Decimal, kind: str) -> None:
        self.cell(ws, r, letter, text, value, kind in ("subtotal", "total"))
        c = ws[f"{letter}{r}"]
        c.number_format, c.alignment = _AMOUNT, Alignment(horizontal="right")
        c.font = Font(name=_FONT, bold=kind in ("subtotal", "total"), color="8A5300" if kind == "warning" else "17231F")
        if kind in ("subtotal", "total"):
            c.border = Border(top=_THIN, bottom=_DOUBLE if kind == "total" else None)

    def column(self, c: dict) -> str:
        return str(c["end"]) if c["kind"] == "date" else self.t["from_to"].format(**c)

    def ref(self, key: str, row: str, letter: str) -> str:
        sheet, r = self.at[key, row]
        return f"'{sheet}'!{letter}{r}"

    def statement(self, key: str, columns: list[tuple[st.Period | None, list[dict]]]) -> None:
        s = self.report["statements"][key]
        span = self.t["as_at" if key == "position" else "span"].format(**self.report)
        noted, count = key in ("position", "profit"), len(s["columns"])
        widths = (58, *((9,) if noted else ()), *(20,) * count, *((90,) if key == "cash_flows" else ()))
        ws = self.sheet(self.t["sheets"][key], self.t[key], f"{span} ({self.t['indirect']})" if key == "cash_flows" else span, widths)
        letters = [get_column_letter(n + (3 if noted else 2)) for n in range(count)]
        r = self.head(ws, ["", *([self.a["note"]] if noted else []), *map(self.column, s["columns"]), *([self.a["how"]] if key == "cash_flows" else [])])
        parts = [{r["key"]: r["parts"] for r in rows} for _, rows in columns]
        top, before = r + 1, None  # first row of the running block, and the subtotal above it
        for x in s["rows"]:
            r += 1
            strong = x["kind"] in ("heading", "subtotal", "total")
            self.at[key, x["key"]] = ws.title, r
            label = self.text(ws, r, 1, x[self.lang], bold=strong, indent=0 if strong else 1, color="8A5300" if x["kind"] == "warning" else "17231F")
            if noted and x["key"] in self.notes:
                self.text(ws, r, 2, None)
                ws.cell(r, 2, self.notes[x["key"]]).alignment = Alignment(horizontal="center")
            if x["kind"] == "heading":
                top, before = r + 1, None
                continue
            for n, letter in enumerate(letters):
                if not s["available"][n]:
                    if x["kind"] == "total":
                        self.text(ws, r, ws[f"{letter}1"].column, self.t["na"]).alignment = Alignment(horizontal="center")
                    continue
                p = columns[n][0]
                here = lambda *rows, letter=letter: "=" + "+".join(f"{letter}{self.at[key, k][1]}" for k in rows)
                fixed = {
                    "total_assets": ("total_non_current_assets", "total_current_assets"), "total_liabilities": ("total_non_current_liabilities", "total_current_liabilities"),
                    "total_equity_liabilities": ("total_equity", "total_liabilities"), "cash_change": ("net_operating", "net_investing", "net_financing"), "cash_end": ("cash_start", "cash_change"),
                }  # fmt: skip
                if x["key"] in fixed:
                    text = here(*fixed[x["key"]])
                elif x["kind"] in ("subtotal", "total") and not parts[n].get(x["key"]):
                    text = "=" + "+".join(([f"{letter}{before}"] if before else []) + ([f"SUM({letter}{top}:{letter}{r - 1})"] if r > top else [])) or "0"
                    text = "=0" if text == "=" else text
                elif not parts[n].get(x["key"]):
                    text = "=0"  # a line the other column has
                elif key == "position" and x["key"] == "profit_ytd":
                    text = f"=-{self.profit_accounts(self.cols[id(p.end)])}" if not p.end.closes_year else "=0"
                else:
                    figures = {y.key: self.ref("profit", y.key, get_column_letter(3 + n)) for y in parts[n][x["key"]] if y.source == "figure"}
                    text = self.compile(p, parts[n][x["key"]], figures, f"$A{r}" if noted else None)
                self.show(ws, r, letter, text, _money(x["values"][n]), x["kind"])
            if key == "cash_flows":
                mine = next((q[x["key"]] for q in parts if q.get(x["key"])), [])
                self.text(ws, r, count + 2, self.a["h_sum"] if x["key"] == "cash_end" else self.how(mine), size=9, color="5C6A65")
            if x["kind"] in ("subtotal", "total"):
                top, before = r + 1, r if key == "profit" else None
            label.alignment = Alignment(vertical="center", indent=0 if strong else 1, readingOrder=2 if self.lang == "ar" else 1)
        if noted:
            self.text(ws, r + 2, 1, self.a["tb_note"], size=9, color="5C6A65")
        elif key == "cash_flows":
            ws.print_area = f"A1:{letters[-1]}{r}"

    def equity(self, columns: list[tuple[st.Period | None, list[dict]]]) -> None:
        s = self.report["statements"]["equity"]
        tables = [(n, c, t) for n, (c, t) in enumerate(zip(s["columns"], s["tables"], strict=True)) if t]
        if not tables:
            return
        width = max(len(t["columns"]) for _, _, t in tables) + 1
        ws = self.sheet(self.t["sheets"]["equity"], self.t["equity"], self.t["span"].format(**self.report), (52, *(20,) * width), wide=True)
        r = ws.max_row
        for n, column, table in tables:
            r += 2
            self.text(ws, r, 1, self.t["span"].format(**column), bold=True)
            r = self.head(ws, ["", *(c[self.lang] for c in table["columns"]), self.t["total"]])
            p, rows = columns[n]
            keys, parts = [c["key"] for c in table["columns"]], {x["key"]: x["parts"] for x in rows}
            total = get_column_letter(len(keys) + 2)
            first = r + 1
            for x in table["rows"]:
                r += 1
                self.text(ws, r, 1, x[self.lang], bold=x["kind"] in ("subtotal", "total"), color="8A5300" if x["kind"] == "warning" else "17231F")
                self.at[f"equity{n}", x["key"]] = ws.title, r
                for k, letter in zip(keys, (get_column_letter(i) for i in range(2, len(keys) + 2)), strict=True):
                    text = f"=SUM({letter}{first}:{letter}{r - 1})" if x["key"] == "closing" else self.equity_cell(p, x["key"], k, parts[x["key"]], n, keys, r)
                    self.show(ws, r, letter, text, _money(x["cells"][k]), x["kind"])
                self.show(ws, r, total, f"=SUM(B{r}:{get_column_letter(len(keys) + 1)}{r})", _money(x["value"]), x["kind"])
        ws.freeze_panes = None

    def equity_cell(self, p: st.Period, row: str, column: str, parts: list[st.Part], n: int, keys: list[str], r: int) -> str:
        """Movements stand in the column they belong to: explanations and what is unexplained, in retained earnings."""
        kept = column == "retained_earnings"
        if row == "to_reserve":
            if kept:
                others = [f"{get_column_letter(i)}{r}" for i, k in enumerate(keys, 2) if k in ("statutory_reserve", "other_reserves")]
                return "=-(" + "+".join(others) + ")" if others else "=0"
            return self.compile(p, st.change(column), {}) if column in ("statutory_reserve", "other_reserves") else "=0"
        if row == "capitalised":
            sign = {"capital": 1, "retained_earnings": -1}.get(column)
            return self.compile(p, [st.Part("entry", "capitalised", sign)], {}) if sign else "=0"
        if row in ("net_profit", "dividends", "prior_year", "unexplained"):
            mine = parts if kept else []
        elif row == "capital_change":
            mine = parts if column == "capital" else []
        else:
            mine = [x for x in parts if x.key == column or (kept and x.source == "figure")]
        start = self.side(p).start
        opening = "0" if p.start.closes_year else self.profit_accounts(start)
        return self.compile(p, mine, {"net_profit": self.ref("profit", "net_profit", get_column_letter(3 + n)), "profit_ytd_start": f"(-{opening})" if opening != "0" else "0"})

    # ---- the notes

    def note_sheet(self, key: str) -> None:
        """One schedule for each line of a statement: its accounts, their movement, and whether it agrees."""
        now = self.sides[0]
        before = self.sides[1] if len(self.sides) > 1 else None
        kinds = dict(self.heads)
        if key == "position":
            taken = [(x, h) for x, h in ((now.start, "start0"), (now.debit, "debit0"), (now.credit, "credit0")) if x]
            ends = [(now.end, kinds["adjusted"], 0)]
            other = self.c.other and self.cols[id(self.c.other)]
            if other and other != now.start:
                ends.append((other, self.a["balance"].format(day=self.c.other_day), 1))
        else:
            taken = [(x, h) for x, h in ((now.debit, "debit0"), (now.credit, "credit0")) if x]
            sides = [(n, s, s.end if s.p.start_is_year_start else s.change) for n, s in enumerate((now, before)) if s]
            ends = [(source, self.a["amount"].format(day=s.last), n) for n, s, source in sides if source]
        # Letters on this sheet: movement, the auditor's net adjustment, then the balances that go to the statement
        here = [(get_column_letter(n), x, kinds[h]) for n, (x, h) in enumerate(taken, 3)]
        adj = get_column_letter(3 + len(here))
        tails = [(get_column_letter(4 + len(here) + n), *x) for n, x in enumerate(ends)]
        letters = [x for x, _, _ in here] + [adj] + [x for x, *_ in tails]
        opening = next((x for x, source, _ in here if key == "position" and source == now.start and self.c.other is now.p.start), None)

        ws = self.sheet(self.a[f"{key}_notes"], self.a[f"{key}_notes"], self.a["notes_sub"], (58, 13, *(18,) * len(letters)), wide=True, exact=True)
        r, shown = ws.max_row, self.report["statements"][key]
        for x in shown["rows"]:
            face = x["key"]
            if face not in self.notes or x["kind"] != "line":
                continue
            r += 2
            self.note_at[face] = ws.title, r
            sheet, place = self.at[key, face]
            title = self.text(ws, r, 1, f"{self.notes[face]}. {x[self.lang]}", bold=True, size=12)
            title.font = Font(name=_FONT, bold=True, size=12, color=self.shades["main"])
            self.link(self.text(ws, r, 2, self.a["back"], size=9), sheet, place)
            self.link(self.wb[sheet].cell(place, 2), ws.title, r)
            r = self.head(ws, [self.a["name"], self.a["code"], *(h for _, _, h in here), self.a["adj"], *(h for _, _, h, _ in tails)])
            lines = [k for k in x["lines"] if k in self.tb_lines]
            sums = []
            for line in lines:
                first = r + 1
                for a in sorted((a for a in self.tb_row if self.books.mapping[a] == line), key=self.tb_row.get):
                    r += 1
                    t, account = self.tb_row[a], self.books.accounts[a]
                    self.text(ws, r, 1, self.name(account), indent=1)
                    self.link(self.text(ws, r, 2, account.code), self.a["tb"], t)
                    for letter, source in [(x, s) for x, s, _ in here] + [(x, s) for x, s, *_ in tails]:
                        self.cell(ws, r, letter, f"='{self.a['tb']}'!{source}{t}", self.value(self.tb, f"{source}{t}"))
                    self.cell(ws, r, adj, f"='{self.a['tb']}'!{self.adjust[0]}{t}-'{self.a['tb']}'!{self.adjust[1]}{t}", ZERO)
                    if not any(self.value(ws, f"{letter}{r}") for letter in letters):  # folded, and still in the total
                        ws.row_dimensions[r].outline_level, ws.row_dimensions[r].hidden = 1, True
                if len(lines) > 1:
                    r += 1
                    self.text(ws, r, 1, self.line(line), bold=True)
                    self.add_up(ws, r, letters, first)
                    sums.append(r)
                else:
                    sums += range(first, r + 1)
            for m in range(self.mv_range[0], self.mv_range[1] + 1) if self.mv_range else ():
                if self.mv.cell(m, 4).value == x[self.lang]:
                    r += 1
                    self.link(self.text(ws, r, 1, self.mv.cell(m, 1).value, indent=1), self.a["moves"], m)
                    balances = [(x, s) for x, s, _ in here if s == now.start] + [(x, s) for x, s, *_ in tails]
                    for letter, source in balances:
                        self.cell(ws, r, letter, f"='{self.a['moves']}'!{source}{m}", self.value(self.mv, f"{source}{m}"))
                    sums.append(r)
            r += 1
            self.text(ws, r, 1, self.t["total"], bold=True)
            for letter in letters:
                span = f"SUM({letter}{sums[0]}:{letter}{sums[-1]})" if sums and sums == list(range(sums[0], sums[-1] + 1)) else "+".join(f"{letter}{n}" for n in sums) or "0"
                self.cell(ws, r, letter, f"={span}", sum((self.value(ws, f"{letter}{n}") for n in sums), ZERO), True)
                ws[f"{letter}{r}"].border = Border(top=_THIN, bottom=_DOUBLE)
                ws[f"{letter}{r}"].fill = PatternFill("solid", fgColor=self.shades["soft"])
            total = r
            self.text(ws, r + 1, 1, self.a["in_statement"], color="5C6A65")
            self.text(ws, r + 2, 1, self.a["agrees"], color="5C6A65")
            r += 2
            sign = 1 if key == "position" and LINES[x["lines"][0]].block.endswith("assets") else -1
            for letter, n in [(x, n) for x, _, _, n in tails] + ([(opening, 1)] if opening else []):
                if not shown["available"][n]:
                    continue
                source = f"'{sheet}'!{get_column_letter(3 + n)}{place}"
                figure = _money(x["values"][n]) * sign
                self.cell(ws, r - 1, letter, f"={'' if sign > 0 else '-'}{source}", figure)
                agrees = abs(self.value(ws, f"{letter}{total}") - figure) < Decimal("0.01")
                self.formula(ws, r, ws[f"{letter}1"].column, f'=IF(ABS({letter}{total}-{letter}{r - 1})<0.01,"{self.t["yes"]}","{self.t["no"]}")', self.t["yes" if agrees else "no"])
                ws[f"{letter}{r}"].alignment = Alignment(horizontal="right")
        ws.sheet_properties.outlinePr.summaryBelow = True
        self.differs.append(f"COUNTIF('{ws.title}'!$C$1:${letters[-1]}${r},\"{self.t['no']}\")")
        ws.freeze_panes = None
        ws.print_title_rows = None

    def link_notes(self) -> None:
        """From each account and presentation entry to the note it is part of."""
        numbers = {n: self.note_at[face] for face, n in self.notes.items() if face in self.note_at}
        for ws, rows in ((self.tb, self.tb_range), (self.mv, self.mv_range)):
            for r in range(rows[0], rows[1] + 1) if rows else ():
                if to := numbers.get(ws.cell(r, 6).value):
                    self.link(ws.cell(r, 6), *to)

    def ageing(self, now: dict, before: dict | None) -> None:
        """What customers owe by days overdue, with the comparative date when its ageing has the same bands."""
        other = [str(before["end"])] if before else []
        title, owed, rate, allowance = self.a["ageing_head"]
        ws = self.sheet(self.a["ageing"], self.a["ageing"], self.a["ageing_sub"], (52, *(20,) * (3 + len(other))), exact=True)
        r = self.head(ws, [title, owed.format(day=now["end"]), *(owed.format(day=d) for d in other), rate, allowance])
        first, last = r + 1, get_column_letter(len(other) + 4)
        whole = lambda x: sum((Decimal(s["balance"]) for s in x["specific"]), ZERO)
        rows = [(band_name(_DAYS[self.lang], b), Decimal(b["amount"]), n, b["rate"], b["allowance"]) for n, b in enumerate(now["bands"])]
        if now["specific"] or (before and before["specific"]):
            rows.append((self.a["ageing_own"], whole(now), None, None, str(sum((Decimal(x["allowance"]) for x in now["specific"]), ZERO))))
        for name, amount, n, percent, needed in rows:
            r += 1
            self.text(ws, r, 1, name)
            self.exact(ws, r, 2, amount)
            if before:
                self.exact(ws, r, 3, whole(before) if n is None else Decimal(before["bands"][n]["amount"]))
            if now["final"]:
                self.exact(ws, r, len(other) + 3, percent and Decimal(percent))
                ws.cell(r, len(other) + 3).number_format = "0.00##"
                self.exact(ws, r, len(other) + 4, Decimal(needed or 0))
        r += 1
        self.text(ws, r, 1, self.t["total"], bold=True)
        self.add_up(ws, r, ["B", *(["C"] if before else []), *([last] if now["final"] else [])], first)
        total = r
        accounts = lambda line, letter: self.sum_of(letter, "E", f'"{self.line(line)}"')
        found = [("B", now, self.closing)] + ([("C", before, self.cols[id(self.c.other)])] if before else [])
        for n, key in enumerate(("ageing_credit", "ageing_net", "ageing_tb"), 1):
            self.text(ws, total + n, 1, self.a[key], bold=n == 2)
        for x, y, letter in found:
            self.exact(ws, total + 1, ws[f"{x}1"].column, -Decimal(y["credits"]))
            self.cell(ws, total + 2, x, f"={x}{total}+{x}{total + 1}", Decimal(y["total"]), True)
            self.cell(ws, total + 3, x, "=" + accounts("receivables_gross", letter), Decimal(y["control"]))
        if now["final"]:
            self.text(ws, total + 5, 1, self.a["ageing_booked"])
            self.cell(ws, total + 5, last, "=-" + accounts("receivables_allowance", self.closing), Decimal(now["recorded"]))
        else:
            self.text(ws, total + 5, 1, self.a["ageing_wait"], color="8A5300")

    def missing(self, aged: bool = False) -> None:
        ws = self.sheet(self.a["missing"], self.a["missing"], self.a["missing_sub"], (44, 70, 60), wide=True)
        r = self.head(ws, self.a["missing_head"])
        for lines, title, needs in _MISSING:
            if (lines and not self.tb_lines & set(lines)) or (aged and lines == ("receivables_gross",)):
                continue
            r += 1
            self.text(ws, r, 1, title[self.n], bold=True, wrap=True)
            self.text(ws, r, 2, needs[self.n], wrap=True)
            self.text(ws, r, 3, None, wrap=True).fill = PatternFill("solid", fgColor=_INPUT)
            ws.row_dimensions[r].height = 34

    # ---- the first page

    def index(self, ws, r: int) -> None:
        """Links to the sheets, listed below row `r`, and the totals that have to agree."""
        names = {self.a[k]: k for k in ("tb", "moves", "position_notes", "profit_notes", "ageing", "missing")} | {v: k for k, v in self.t["sheets"].items()}
        names |= {self.t[k]: k for k in ("partners", "issues")}
        for sheet in self.wb.sheetnames[1:]:
            r += 1
            self.link(self.text(ws, r, 1, sheet), sheet, 1)
            self.text(ws, r, 2, self.a["about"][names[sheet]], wrap=True)
            ws.row_dimensions[r].height = 30
        r += 2
        self.text(ws, r, 1, self.a["checks"], bold=True, size=13)
        r = self.head(ws, self.a["check_head"])
        ws.freeze_panes = None
        ws.print_title_rows = None
        tb, total, end = f"'{self.a['tb']}'!", self.tb_range[1] + 1, self.sides[0].end
        figure = lambda key, row, n=0: self.ref(key, row, get_column_letter(n + (3 if key in ("position", "profit") else 2)))

        def shown(key: str, row: str) -> Decimal:
            return _money(next(x["values"][0] for x in self.report["statements"][key]["rows"] if x["key"] == row))

        checks = [("c_tb", f"{tb}{end}{total}", self.value(self.tb, f"{end}{total}"), "0", ZERO)]
        if self.sides[0].debit:
            d, c = (f"{x}{total}" for x in (self.sides[0].debit, self.sides[0].credit))
            checks.append(("c_moves", tb + d, self.value(self.tb, d), tb + c, self.value(self.tb, c)))
        checks.append(("c_adjust", f"{tb}{self.adjust[0]}{total}", ZERO, f"{tb}{self.adjust[1]}{total}", ZERO))
        if self.mv_range:
            a, b = self.mv_range
            value = sum((self.value(self.mv, f"{end}{n}") for n in range(a, b + 1)), ZERO)
            checks.append(("c_present", f"SUM('{self.a['moves']}'!{end}{a}:{end}{b})", value, "0", ZERO))
        checks.append(("c_position", figure("position", "total_assets"), shown("position", "total_assets"), figure("position", "total_equity_liabilities"), shown("position", "total_equity_liabilities")))
        if self.report["statements"]["profit"]["available"][0]:
            letter = end if self.c.now.start_is_year_start else self.sides[0].change
            books = -sum((self.value(self.tb, f"{letter}{r}") for a, r in self.tb_row.items() if self.statement_of(self.books.mapping[a]) == "profit"), ZERO)
            checks.append(("c_profit", figure("profit", "net_profit"), shown("profit", "net_profit"), f"-{self.profit_accounts(letter)}", books))
        if ("equity0", "closing") in self.at:
            table = self.report["statements"]["equity"]["tables"][0]
            closing = self.ref("equity0", "closing", get_column_letter(len(table["columns"]) + 2))
            checks.append(("c_equity", closing, _money(table["rows"][-1]["value"]), figure("position", "total_equity"), shown("position", "total_equity")))
        if ("cash_flows", "cash_end") in self.at and self.report["statements"]["cash_flows"]["available"][0]:
            held = ("position", "cash") in self.at
            checks.append(("c_cash", figure("cash_flows", "cash_end"), shown("cash_flows", "cash_end"), figure("position", "cash") if held else "0", shown("position", "cash") if held else ZERO))
        count = sum(1 for v in self.results.values() if v == self.t["no"])
        checks.append(("c_notes", "+".join(self.differs), Decimal(count), "0", ZERO))
        for name, first, a, second, b in checks:
            r += 1
            self.text(ws, r, 1, self.a[name], wrap=True)
            ws.row_dimensions[r].height = 30
            self.cell(ws, r, "B", f"={first}", a)
            self.cell(ws, r, "C", f"={second}", b)
            self.formula(ws, r, 4, f'=IF(ABS(B{r}-C{r})<0.02,"{self.t["yes"]}","{self.t["no"]}")', self.t["yes" if abs(a - b) < Decimal("0.02") else "no"], True)
            for x in "BCD":
                ws[f"{x}{r}"].alignment = Alignment(horizontal="right", vertical="center")


def workbook(books: Books, columns: Columns, report: dict, lang: str, brand: Brand, ageing: tuple[dict, dict | None] | None = None) -> tuple[str, bytes]:
    """`ageing`: the doubtful debts calculation at the end of the period, and at the comparative date."""
    b = _File(books, columns, report, lang, brand)
    m, now, before = books.mapping, columns.now, columns.before
    keep = columns.lines(m)

    def rows(f, p: st.Period | None) -> tuple[st.Period | None, list[dict]]:
        found = f(p, m, keep) if p else None
        found = found["rows"] if isinstance(found, dict) else found
        return (p, found) if found else (None, [])

    position = lambda s: rows(lambda p, m, keep: st.position(p.end, m, keep), s and st.Period(s))
    both = lambda f: [rows(f, now), rows(f, before)]
    front = b.sheet(b.a["index"], b.a["index_title"], b.a["index_sub"], (60, 74, 24, 16), exact=True)
    listed = b.head(front, b.a["index_head"])
    b.trial_balance()
    named = b.partners()
    b.moves(named)
    shown = report["statements"]
    b.statement("position", [position(now.end), position(columns.other)])
    b.statement("profit", [*both(st.profit_or_loss), *([rows(st.profit_or_loss, columns.whole)] if columns.whole else [])])
    if any(shown["comprehensive"]["available"]) and not shown["comprehensive"]["no_other"]:
        b.statement("comprehensive", both(st.comprehensive_income))
    b.equity(both(st.changes_in_equity))
    if any(shown["cash_flows"]["available"]):
        b.statement("cash_flows", both(st.cash_flows))
    b.note_sheet("position")
    if any(shown["profit"]["available"][:2]):
        b.note_sheet("profit")
    b.link_notes()
    if named:  # the names come after the notes that sum them
        b.wb.move_sheet(b.t["partners"], len(b.wb.sheetnames))
    if ageing:
        b.ageing(*ageing)
    b.missing(bool(ageing) and ageing[0]["final"])
    b.issues()
    b.index(front, listed)
    return b.t["file"].format(**report), b.content()
