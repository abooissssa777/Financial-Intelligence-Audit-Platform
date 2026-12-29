"""The lines of the financial statements, and suggestions for which account belongs to which line.

A suggestion is never applied by itself: a user confirms it. An account without a confirmed line stops the statements.
"""

import re
from dataclasses import dataclass

from .numbers import fold


@dataclass(frozen=True)
class Line:
    code: str  # what an account is mapped to
    block: str  # the part of the statement it is shown in
    face: str  # the row it is shown on; a cost and its accumulated depreciation share one, so the row is net
    type: str
    section: str | None
    contra: bool
    ar: str
    en: str


POSITION_BLOCKS = ("non_current_assets", "current_assets", "equity", "non_current_liabilities", "current_liabilities")

_NCA, _CA, _NCL, _CL = "asset_non_current", "asset_current", "liability_non_current", "liability_current"


def _asset(block: str, section: str, *rows):
    return [Line(c, block, face or c, "asset", section, contra, ar, en) for c, face, contra, ar, en in rows]


_ALL = [
    *_asset(
        "non_current_assets", _NCA,
        ("ppe_cost", "ppe", False, "ممتلكات وآلات ومعدات - التكلفة", "Property, plant and equipment - cost"),
        ("ppe_depreciation", "ppe", True, "ممتلكات وآلات ومعدات - مجمع الاستهلاك", "Property, plant and equipment - accumulated depreciation"),
        ("cwip", None, False, "مشروعات تحت التنفيذ", "Capital work in progress"),
        ("rou_cost", "rou", False, "أصول حق الاستخدام - التكلفة", "Right-of-use assets - cost"),
        ("rou_depreciation", "rou", True, "أصول حق الاستخدام - مجمع الاستهلاك", "Right-of-use assets - accumulated depreciation"),
        ("intangibles_cost", "intangibles", False, "أصول غير ملموسة - التكلفة", "Intangible assets - cost"),
        ("intangibles_amortisation", "intangibles", True, "أصول غير ملموسة - مجمع الإطفاء", "Intangible assets - accumulated amortisation"),
        ("biological_non_current", None, False, "أصول حيوية غير متداولة", "Biological assets, non-current"),
        ("investments", None, False, "استثمارات", "Investments"),
        ("other_non_current_assets", None, False, "أصول غير متداولة أخرى", "Other non-current assets"),
    ),
    *_asset(
        "current_assets", _CA,
        ("inventory_cost", "inventory", False, "مخزون", "Inventories"),
        ("inventory_allowance", "inventory", True, "مخصص المخزون", "Inventory allowance"),
        ("biological_current", None, False, "أصول حيوية متداولة", "Biological assets, current"),
        ("receivables_gross", "receivables", False, "عملاء", "Trade receivables"),
        ("receivables_allowance", "receivables", True, "مخصص الخسائر الائتمانية المتوقعة - عملاء", "Expected credit loss allowance - receivables"),
        ("due_from_related", None, False, "مستحق من أطراف ذات علاقة", "Due from related parties"),
        ("prepayments", None, False, "مصروفات مدفوعة مقدمًا وأرصدة مدينة أخرى", "Prepayments and other receivables"),
        ("supplier_advances_gross", "supplier_advances", False, "دفعات مقدمة للموردين", "Advances to suppliers"),
        ("supplier_advances_allowance", "supplier_advances", True, "مخصص الخسائر الائتمانية المتوقعة - دفعات مقدمة للموردين", "Expected credit loss allowance - advances to suppliers"),
        ("tax_receivable", None, False, "ضرائب وزكاة مستردة", "Tax and zakat recoverable"),
        ("other_current_assets", None, False, "أصول متداولة أخرى", "Other current assets"),
        ("cash", None, False, "نقد وما في حكمه", "Cash and cash equivalents"),
    ),
    *[
        Line(c, "equity", c, "equity", None, False, ar, en)
        for c, ar, en in (
            ("capital", "رأس المال", "Share capital"),
            ("statutory_reserve", "احتياطي نظامي", "Statutory reserve"),
            ("other_reserves", "احتياطيات أخرى", "Other reserves"),
            ("other_comprehensive_reserve", "احتياطي الدخل الشامل الآخر", "Other comprehensive income reserve"),
            ("partners_current", "جاري الشركاء", "Partners' current accounts"),
            ("retained_earnings", "أرباح مبقاة", "Retained earnings"),
        )
    ],
    *[
        Line(c, "non_current_liabilities", c, "liability", _NCL, False, ar, en)
        for c, ar, en in (
            ("loans_non_current", "قروض طويلة الأجل", "Long-term loans"),
            ("lease_non_current", "التزامات عقود الإيجار - الجزء غير المتداول", "Lease liabilities, non-current portion"),
            ("end_of_service", "التزامات منافع الموظفين", "Employee benefit obligations"),
            ("other_non_current_liabilities", "التزامات غير متداولة أخرى", "Other non-current liabilities"),
        )
    ],
    *[
        Line(c, "current_liabilities", c, "liability", _CL, False, ar, en)
        for c, ar, en in (
            ("trade_payables", "موردون", "Trade payables"),
            ("accruals", "مصروفات مستحقة وأرصدة دائنة أخرى", "Accruals and other payables"),
            ("customer_advances", "دفعات مقدمة من العملاء", "Advances from customers"),
            ("due_to_related", "مستحق إلى أطراف ذات علاقة", "Due to related parties"),
            ("loans_current", "قروض قصيرة الأجل", "Short-term loans"),
            ("lease_current", "التزامات عقود الإيجار - الجزء المتداول", "Lease liabilities, current portion"),
            ("dividends_payable", "توزيعات أرباح مستحقة", "Dividends payable"),
            ("vat_payable", "ضريبة القيمة المضافة المستحقة", "VAT payable"),
            ("zakat_payable", "زكاة مستحقة", "Zakat payable"),
            ("provisions", "مخصصات", "Provisions"),
            ("other_current_liabilities", "التزامات متداولة أخرى", "Other current liabilities"),
        )
    ],
    *[
        Line(c, "profit_or_loss", face, "income" if section.startswith("income") else "expense", section, contra, ar, en)
        for c, face, section, contra, ar, en in (
            ("revenue_gross", "revenue", "income_revenue", False, "إيرادات", "Revenue"),
            ("revenue_deductions", "revenue", "income_revenue", True, "مردودات ومسموحات وخصومات المبيعات", "Sales returns, allowances and discounts"),
            ("cost_of_sales_direct", "cost_of_sales", "expense_cost_of_sales", False, "تكلفة المبيعات", "Cost of sales"),
            ("cost_of_sales_depreciation", "cost_of_sales", "expense_cost_of_sales", False, "استهلاك ضمن تكلفة المبيعات", "Depreciation in cost of sales"),
            ("cost_of_sales_rou", "cost_of_sales", "expense_cost_of_sales", False, "استهلاك حق الاستخدام ضمن تكلفة المبيعات", "Right-of-use depreciation in cost of sales"),
            ("selling_expenses", "selling", "expense_selling", False, "مصروفات بيع وتسويق", "Selling and marketing expenses"),
            ("selling_depreciation", "selling", "expense_selling", False, "استهلاك ضمن مصروفات البيع والتسويق", "Depreciation in selling and marketing"),
            ("selling_rou", "selling", "expense_selling", False, "استهلاك حق الاستخدام ضمن مصروفات البيع والتسويق", "Right-of-use depreciation in selling and marketing"),
            ("admin_expenses", "admin", "expense_admin", False, "مصروفات عمومية وإدارية", "General and administrative expenses"),
            ("admin_depreciation", "admin", "expense_admin", False, "استهلاك ضمن المصروفات العمومية والإدارية", "Depreciation in general and administrative"),
            ("admin_rou", "admin", "expense_admin", False, "استهلاك حق الاستخدام ضمن المصروفات العمومية والإدارية", "Right-of-use depreciation in general and administrative"),
            ("credit_losses", "credit_losses", "expense_other", False, "(خسائر) عكس خسائر ائتمانية متوقعة", "Expected credit losses (charge) / reversal"),
            ("biological_gain", "biological_gain", "income_other", False, "أرباح (خسائر) التغير في القيمة العادلة للأصول الحيوية", "Gain (loss) from changes in fair value of biological assets"),
            ("other_income_general", "other_income", "income_other", False, "إيرادات أخرى", "Other income"),
            ("disposal_gain", "other_income", "income_other", False, "أرباح (خسائر) بيع ممتلكات وآلات ومعدات", "Gain (loss) on disposal of property, plant and equipment"),
            ("other_expenses", "other_expenses", "expense_other", False, "مصروفات أخرى", "Other expenses"),
            ("finance_income", "finance_income", "income_other", False, "إيرادات تمويل", "Finance income"),
            ("finance_cost_paid", "finance_cost", "expense_finance", False, "تكاليف تمويل", "Finance costs"),
            ("finance_cost_lease", "finance_cost", "expense_finance", False, "فائدة التزامات عقود الإيجار", "Interest on lease liabilities"),
            ("associates_share", "associates_share", "income_other", False, "الحصة في نتائج شركات زميلة ومشاريع مشتركة", "Share of results of associates and joint ventures"),
            ("zakat", "zakat", "expense_zakat_tax", False, "الزكاة", "Zakat"),
        )
    ],
]  # fmt: skip

LINES: dict[str, Line] = {x.code: x for x in _ALL}

# Titles of rows that net several lines, and of totals. The rest take the title of their only line.
FACE_TITLES = {
    "ppe": ("ممتلكات وآلات ومعدات، بالصافي", "Property, plant and equipment, net"),
    "rou": ("أصول حق الاستخدام، بالصافي", "Right-of-use assets, net"),
    "intangibles": ("أصول غير ملموسة، بالصافي", "Intangible assets, net"),
    "inventory": ("مخزون، بالصافي", "Inventories, net"),
    "receivables": ("عملاء، بالصافي", "Trade receivables, net"),
    "supplier_advances": ("دفعات مقدمة للموردين، بالصافي", "Advances to suppliers, net"),
    "revenue": ("الإيرادات", "Revenue"),
    "cost_of_sales": ("تكلفة المبيعات", "Cost of sales"),
    "selling": ("مصروفات بيع وتسويق", "Selling and marketing expenses"),
    "admin": ("مصروفات عمومية وإدارية", "General and administrative expenses"),
    "other_income": ("إيرادات أخرى، بالصافي", "Other income, net"),
    "finance_cost": ("تكاليف تمويل", "Finance costs"),
}


def face_title(face: str) -> tuple[str, str]:
    if face in FACE_TITLES:
        return FACE_TITLES[face]
    x = next(x for x in LINES.values() if x.face == face)
    return x.ar, x.en


def allowed(line: str, type_: str | None) -> bool:
    """Income and expense accounts stay in profit or loss, and the others in the statement of financial position."""
    if line not in LINES:
        return False
    return type_ is None or (LINES[line].block == "profit_or_loss") == (type_ in ("income", "expense"))


def line_list() -> list[dict]:
    return [{"code": x.code, "block": x.block, "ar": x.ar, "en": x.en} for x in LINES.values()]


_NAMES = {fold(n): x.code for x in _ALL for n in (x.code, x.ar, x.en)}


def read(text: str) -> str | None:
    """The line a cell names, as the template's list writes it."""
    return _NAMES.get(fold(text))


def placed(line: str) -> tuple[str, str | None, bool | None]:
    """(type, section, contra) of an account that has nothing but its line."""
    x = LINES[line]
    return x.type, x.section, x.contra or None


def differs(line: str, type_: str | None, section: str | None) -> bool:
    """The line is not where the chart of accounts puts the account, so a person should look at it."""
    x = LINES[line]
    if line in ("credit_losses", "zakat", "finance_cost_lease", "finance_cost_paid"):
        return type_ != "expense"
    if line in ("biological_gain", "associates_share"):  # a gain one year and a loss the next
        return type_ not in ("income", "expense")
    return x.type != type_ or bool(section and x.section and section != x.section)


def _any(text: str, *terms: str) -> bool:
    return any(t in text for t in terms)


def _words(*words: str) -> re.Pattern:
    """Whole words, with "and", "the", "for" or "with" joined on: "مدى" the card is not part of "مدينون"."""
    return re.compile(rf"(?<!\w)(?:و|ف)?(?:ال|لل|بال|ب|ل)?(?:{'|'.join(words)})(?!\w)")


_CARD = _words("مدي", "شبكه", "شبكات", "mada")
_GUARANTEE = ("خطاب ضمان", "خطابات ضمان", "خطابات الضمان", "خطاب الضمان", "هامش ضمان", "غطاء ضمان", "ضمان بنكي", "ضمانات بنكيه", "ضمانات", "اعتمادات مستنديه", "اعتماد مستندي", "guarantee", "letter of credit", "letters of credit")
_DEBTORS = _words("مدينون", "مدينين")
_IN_DEBIT = _words("مدين", "مدينه")
_CITY = ("المدينه المنوره", "مدينه الملك", "المدينه الصناعيه", "المدينه الطبيه")
_ANIMALS = _words(
    "ماشيه", "مواشي", "عجل", "عجول", "بقر", "بقره", "ابقار", "غنم", "اغنام", "خروف", "خرفان", "خراف", "نعاج", "ماعز", "ابل", "بعير", "ناقه", "نوق", "حاشي", "حواشي", "دواجن",
    "خيول", "حيوانات", "حيويه", "livestock", "cattle", "calf", "calves", "cows?", "sheep", "lambs?", "goats?", "camels?", "poultry", "biological",
)  # fmt: skip
# What an animal business also holds, and is not a living animal of its own: feed, meat, medicine, buildings, customers
_NOT_ANIMALS = (
    "علف", "اعلاف", "لحم", "لحوم", "ذبائح", "ذبيح", "مجمد", "مبرد", "مصنع", "ادويه", "دواء", "لقاح", "بيطر", "مستلزم", "جلود", "حليب", "البان", "مضاد", "سماد", "نقل", "حظائر", "حظيره", "مباني",
    "مبني", "معدات", "الات", "سيارات", "شاحن", "عملاء", "عميل", "مورد", "دفعات", "مقدم", "ذمم", "تامين", "مصروف", "بنك", "صندوق",
    "feed", "meat", "carcass", "frozen", "chilled", "medicine", "vaccin", "veterinar", "milk", "hides", "building", "equipment", "vehicle", "truck", "customer", "supplier", "receivable", "prepaid", "advance", "bank",
)  # fmt: skip


def is_animal(name: str | None, group: str | None = "") -> bool:
    """Living animals, which IAS 41 shows apart from inventories."""
    n = fold(name)
    return not _any(n, *_NOT_ANIMALS) and bool(_ANIMALS.search(f"{n} {fold(group)}"))


_DEPRECIATION = ("اهلاك", "استهلاك", "اطفاء", "depreciation", "amortisation", "amortization")
_CREDIT_LOSS = ("خسائر ائتمان", "ديون مشكوك", "ديون معدومه", "credit loss", "doubtful", "bad debt")
_ROU = ("حق استخدام", "حقوق استخدام", "حقوق الاستخدام", "حق الاستخدام", "right of use")
_LEASE = ("عقود الايجار", "التزام الايجار", "التزامات الايجار", "عقود ايجار", "lease")
_ZAKAT = ("زكاه", "zakat")
_VAT = ("القيمه المضافه", "vat")
_END_OF_SERVICE = ("نهايه الخدمه", "ترك الخدمه", "end of service", "eosb")
_RELATED = ("ذات علاقه", "ذات العلاقه", "ذوي علاقه", "related part")


def suggest(type_: str | None, section: str | None, contra: bool, name: str, group: str = "") -> str | None:
    """The likely line, or None when neither the name nor the classification settles it."""
    n = fold(name)
    both = f"{n} {fold(group)}"
    if type_ == "asset":
        return _suggest_asset(section, contra, n, both, is_animal(name, group))
    if type_ == "liability":
        # An allowance filed with liabilities belongs against the asset it reduces
        if _any(n, *_CREDIT_LOSS):
            return _allowance(n)
        return _suggest_liability(section, n, both)
    if type_ == "equity":
        return _suggest_equity(both)
    if type_ in ("income", "expense"):
        if _any(n, "القيمه العادله", "fair value") and is_animal(name):
            return "biological_gain"
        if _any(n, "زميله", "associate") and not _any(n, "مستحق", "اتعاب", "fees"):
            return "associates_share"
    if type_ == "income":
        if _any(n, "راسمالي", "بيع اصول", "disposal", "capital gain"):
            return "disposal_gain"
        if section == "income_other":
            return "finance_income" if _any(n, "فوائد", "مرابحه", "interest", "finance income") else "other_income_general"
        if section == "income_revenue":
            return "revenue_deductions" if contra or _any(n, "مردود", "مسموح", "return") else "revenue_gross"
        return None
    if type_ == "expense":
        return _suggest_expense(section, n)
    return None


def _allowance(n: str) -> str:
    supplier = _any(n, "مورد", "supplier", "vendor", "دفعات مقدمه")
    return "supplier_advances_allowance" if supplier else "receivables_allowance"


def _suggest_asset(section: str | None, contra: bool, n: str, both: str, animal: bool) -> str | None:
    if _any(n, *_CREDIT_LOSS):
        return _allowance(n)
    if _any(both, *_ROU):
        return "rou_depreciation" if contra or _any(n, *_DEPRECIATION) else "rou_cost"
    if animal and section in (_NCA, _CA):
        return "biological_non_current" if section == _NCA else "biological_current"
    if contra or _any(n, "مجمع", "accumulated"):
        if _any(both, "غير ملموس", "intangible"):
            return "intangibles_amortisation"
        if _any(n, *_DEPRECIATION):
            return "ppe_depreciation"
        return "inventory_allowance" if _any(both, "مخزون", "inventor") else None
    if section == _NCA:
        if _any(both, "تحت التنفيذ", "تحت الانشاء", "work in progress", "under construction"):
            return "cwip"
        if _any(both, "غير ملموس", "intangible"):
            return "intangibles_cost"
        if _any(both, "استثمار", "investment"):
            return "investments"
        if _any(both, "ثابته", "ممتلكات", "معدات", "مباني", "fixed asset", "property", "equipment"):
            return "ppe_cost"
        return None
    if section != _CA:
        return None
    if _any(both, *_RELATED):
        return "due_from_related"
    if _any(both, "استثمار", "investment"):
        return "investments"
    if _any(both, "مخزون", "inventor", "بضاعه"):
        return "inventory_cost"
    if _any(n, "دفعات مقدمه للمورد", "supplier advance", "advances to supplier"):
        return "supplier_advances_gross"
    if _any(both, "مقدمه", "مقدما", "prepaid", "prepayment", "سلف", "عهد", "تامين", "advance", "deposit"):
        return "prepayments"
    if _any(n, *_GUARANTEE):  # money the bank holds against a guarantee cannot be drawn on demand, so it is not cash
        return "prepayments"
    if _any(both, "عملاء", "ذمم مدينه", "receivable", "customer"):
        return "receivables_gross"
    if _DEBTORS.search(n):
        return "prepayments" if _any(n, "متنوع", "اخر", "موظف", "sundry", "other") else "receivables_gross"
    if _any(both, "بنك", "بنوك", "مصرف", "صندوق", "نقد", "bank", "cash"):
        return "cash"
    if _any(n, "افتتاحي", "opening balance"):
        return "other_current_assets"
    # Card terminals, and what a bank feed has not matched yet, sit between a sale and the bank
    if _CARD.search(n) or _any(n, "نقاط بيع", "نقاط البيع", "point of sale") or (_any(both, "معلق", "outstanding") and _any(n, "مدفوعات", "مقبوضات", "payment", "receipt")):
        return "cash"
    if _any(both, "وسيط", "معلق", "suspense", "clearing"):
        return "other_current_assets"
    for city in _CITY:
        both = both.replace(city, "")
    if _IN_DEBIT.search(both) or _any(both, *_VAT):
        return "prepayments"
    return None


def _suggest_liability(section: str | None, n: str, both: str) -> str | None:
    current = section == _CL
    # Before tax and zakat: a supplier account for the tax authority is still part of the supplier ledger
    if current and _any(both, "مورد", "supplier", "vendor"):
        return "trade_payables"
    if _any(n, *_END_OF_SERVICE):
        return "end_of_service"
    if _any(n, *_ZAKAT):
        return "zakat_payable"
    if _any(n, *_VAT):
        return "vat_payable"
    if section is None:
        return None
    if _any(both, *_LEASE):
        return "lease_current" if current else "lease_non_current"
    if _any(both, "قرض", "قروض", "تسهيلات", "loan", "borrowing"):
        return "loans_current" if current else "loans_non_current"
    if not current:
        return None
    if _any(both, *_RELATED):
        return "due_to_related"
    if _any(both, "تحت التوزيع", "توزيعات", "dividend"):
        return "dividends_payable"
    if _any(both, "دفعات مقدمه من", "ايرادات مقدمه", "customer advance", "deferred revenue"):
        return "customer_advances"
    if _any(both, "ذمم دائنه", "trade payable", "accounts payable"):
        return "trade_payables"
    if _any(both, "مستحق", "دائنه", "accrued", "accrual"):
        return "accruals"
    return "provisions" if _any(both, "مخصص", "provision") else None


def _suggest_equity(both: str) -> str | None:
    if _any(both, "جاري", "current account"):
        return "partners_current"
    if _any(both, "احتياطي نظامي", "احتياطي قانوني", "statutory reserve", "legal reserve"):
        return "statutory_reserve"
    if _any(both, "دخل شامل", "comprehensive"):
        return "other_comprehensive_reserve"
    if _any(both, "احتياطي", "reserve"):
        return "other_reserves"
    if _any(both, "راس المال", "راس مال", "capital"):
        return "capital"
    return "retained_earnings" if _any(both, "ارباح", "خسائر", "earnings", "profit") else None


def _suggest_expense(section: str | None, n: str) -> str | None:
    if _any(n, *_ZAKAT) or section == "expense_zakat_tax":
        return "zakat"
    if _any(n, *_CREDIT_LOSS):
        return "credit_losses"
    if _any(n, "خصم المسموح", "خصم مسموح", "discount allowed", "sales discount"):
        return "revenue_deductions"
    if section == "expense_finance" or (_any(n, "فائده", "فوائد", "interest") and _any(n, *_LEASE)):
        return "finance_cost_lease" if _any(n, *_LEASE) else "finance_cost_paid"
    depreciation = _any(n, *_DEPRECIATION)
    kind = "rou" if depreciation and _any(n, *_ROU) else "depreciation"
    if section == "expense_cost_of_sales":
        return f"cost_of_sales_{kind}" if depreciation else "cost_of_sales_direct"
    if section in ("expense_selling", "expense_admin"):
        part = section.removeprefix("expense_")
        return f"{part}_{kind}" if depreciation else f"{part}_expenses"
    return "other_expenses" if section == "expense_other" and not depreciation else None
