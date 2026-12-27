"""What an account is for the financial statements: its type, its section, and whether it offsets that section.

Exact wording decides. Wording that only points somewhere becomes a suggestion, which a user has to confirm.
"""

import re
from typing import NamedTuple

from .numbers import fold

# section -> type. Equity has no sections: every equity account is shown on its own line.
SECTIONS = {
    "asset_current": "asset", "asset_non_current": "asset",
    "liability_current": "liability", "liability_non_current": "liability",
    "income_revenue": "income", "income_other": "income",
    "expense_cost_of_sales": "expense", "expense_selling": "expense", "expense_admin": "expense",
    "expense_finance": "expense", "expense_zakat_tax": "expense", "expense_other": "expense",
}  # fmt: skip
TYPES = ("asset", "liability", "equity", "income", "expense")


class Class(NamedTuple):
    type: str | None = None
    section: str | None = None
    contra: bool | None = None  # None: not stated

    @property
    def complete(self) -> bool:
        return self.type == "equity" or self.section is not None

    @property
    def key(self) -> str | None:
        """One word for a choice list: "asset", "asset_current" or "asset_current_contra"."""
        base = self.section or self.type
        return f"{base}_contra" if base and self.contra else base

    def fill(self, other: "Class") -> "Class":
        """Take from `other` only what is still open here. A different type contributes nothing."""
        if self.type and other.type != self.type:
            return self
        return Class(
            self.type or other.type,
            self.section or other.section,
            self.contra if self.contra is not None else other.contra,
        )


NOTHING = Class()


def parse(key: str) -> Class | None:
    base = key.removesuffix("_contra")
    contra = True if base != key else None
    if base in SECTIONS:
        return Class(SECTIONS[base], base, contra)
    return Class(base, None, contra) if base in TYPES else None


def _words(text: str) -> str:
    """Folded text without the Arabic article, so "الأصول المتداولة" and "أصول متداولة" are the same term."""
    text = re.sub(r"(?<!\S)و\s+", "و", fold(text))  # "إدارية و عمومية"
    return " ".join(re.sub(r"^(و?)(?:ال)+(?=\w{3})", r"\1", w) for w in text.split())


_EXACT = {
    "asset": "asset|assets|أصل|أصول|موجودات|الأصول والموجودات",
    "asset_current": "current asset|current assets|asset current|other current asset|other current assets|receivable|receivables|"
    "asset receivable|accounts receivable|accounts receivable a r|account receivable|trade receivables|bank|cash|bank and cash|"
    "cash and bank|asset cash|cash and cash equivalents|prepayment|prepayments|asset prepayments|inventory|stock|"
    "أصول متداولة|موجودات متداولة|أصول قصيرة الأجل|أصول متداولة أخرى|نقد|نقدية|بنك|بنوك|بنك ونقد|نقد وبنوك|نقدية وبنوك|"
    "النقد وما في حكمه|نقد ونقد معادل|مدينون|ذمم مدينة|عملاء|مخزون|مصروفات مقدمة",
    "asset_non_current": "non current asset|non current assets|asset non current|noncurrent asset|noncurrent assets|fixed asset|"
    "fixed assets|asset fixed|property plant and equipment|intangible assets|long term assets|"
    "أصول غير متداولة|موجودات غير متداولة|أصول ثابتة|موجودات ثابتة|أصول طويلة الأجل|أصول غير ملموسة|ممتلكات وآلات ومعدات|"
    "ممتلكات ومعدات",
    "liability": "liability|liabilities|التزام|التزامات|خصوم|مطلوبات",
    "liability_current": "current liability|current liabilities|liability current|other current liability|other current liabilities|"
    "payable|payables|liability payable|accounts payable|accounts payable a p|account payable|trade payables|credit card|"
    "liability credit card|التزامات متداولة|خصوم متداولة|مطلوبات متداولة|التزامات قصيرة الأجل|خصوم قصيرة الأجل|دائنون|ذمم دائنة|"
    "موردون|موردين|بطاقة ائتمان|بطاقات ائتمان",
    "liability_non_current": "non current liability|non current liabilities|liability non current|noncurrent liability|"
    "noncurrent liabilities|long term liability|long term liabilities|term liability|"
    "التزامات غير متداولة|خصوم غير متداولة|مطلوبات غير متداولة|التزامات طويلة الأجل|خصوم طويلة الأجل|مطلوبات طويلة الأجل|خصوم ثابتة",
    "equity": "equity|owners equity|owner s equity|shareholders equity|stockholders equity|equity unaffected|current year earnings|"
    "retained earnings|capital|حقوق ملكية|حقوق ملاك|حقوق مساهمين|حقوق شركاء|حقوق المالك|أرباح السنة الحالية|أرباح العام الحالي|"
    "أرباح مبقاة|رأس المال|رأس مال",
    "income": "income|revenue|revenues|إيراد|إيرادات|دخل",
    "income_revenue": "operating income|operating revenue|sales|sales revenue|direct income|"
    "إيرادات النشاط|إيراد النشاط|إيرادات تشغيلية|إيرادات المبيعات|مبيعات|إيرادات النشاط الرئيسي",
    "income_other": "other income|income other|other revenue|indirect income|non operating income|إيرادات أخرى|إيراد آخر|دخل آخر|"
    "إيرادات غير تشغيلية|إيرادات متنوعة",
    # Operating expenses are shown by function, so this wording alone does not settle selling or administrative
    "expense": "expense|expenses|مصروف|مصروفات|مصاريف|تكاليف ومصروفات|مصروفات وتكاليف|operating expense|operating expenses|"
    "overhead|overheads|مصروفات تشغيلية|مصاريف تشغيلية|مصروفات تشغيل|selling general and administrative expenses|"
    "مصروفات بيعية وإدارية|مصروفات بيعية وعمومية وإدارية",
    "expense_cost_of_sales": "cost of sales|cost of revenue|cost of revenues|cost of goods sold|cogs|direct costs|direct cost|"
    "expense direct cost|direct expenses|تكلفة المبيعات|تكلفة الإيرادات|تكلفة إيراد|تكلفة البضاعة المباعة|تكلفة النشاط|تكاليف مباشرة|"
    "مصروفات مباشرة",
    "expense_selling": "selling expenses|selling and marketing expenses|selling and marketing|marketing expenses|"
    "sales and marketing expenses|selling and distribution expenses|مصروفات بيعية وتسويقية|مصاريف بيعية وتسويقية|"
    "مصروفات بيع وتسويق|مصاريف بيع وتسويق|بيع وتسويق|مصروفات بيعية|مصاريف بيعية|مصروفات تسويقية|مصاريف تسويقية|مصروفات تسويق|"
    "مصروفات بيع وتوزيع|مصاريف بيع وتوزيع",
    "expense_admin": "general and administrative expenses|general and administrative|administrative expenses|"
    "general administrative expenses|مصروفات عمومية وإدارية|مصاريف عمومية وإدارية|مصروفات إدارية وعمومية|مصاريف إدارية وعمومية|"
    "مصروفات إدارية|مصاريف إدارية",
    "expense_finance": "finance cost|finance costs|financial expenses|finance expenses|interest expense|تكاليف تمويل|تكلفة تمويل|"
    "أعباء تمويل|أعباء تمويلية|مصروفات تمويل|مصروفات تمويلية|مصاريف تمويلية|مصاريف بنكية وتمويلية",
    "expense_zakat_tax": "zakat|zakat and tax|zakat and income tax|income tax|income tax expense|زكاة|الزكاة وضريبة الدخل|زكاة وضريبة دخل|"
    "زكاة وضريبة|الزكاة والضريبة|مصروف زكاة|ضريبة دخل",
    "expense_other": "other expense|other expenses|expense other|non operating expenses|مصروفات أخرى|مصاريف أخرى|مصروفات متنوعة|"
    "مصروفات غير تشغيلية",
    "asset_current_contra": "current assets contra|أصول متداولة حساب عكسي",
    "asset_non_current_contra": "non current assets contra|أصول غير متداولة حساب عكسي",
    "income_revenue_contra": "revenue contra|إيرادات النشاط حساب عكسي",
}
# Type wording that says what kind of account it is, but as an account's name could also belong elsewhere
_CELL_ONLY = {"depreciation": Class("expense"), "expense depreciation": Class("expense"), "استهلاك": Class("expense"), "اهلاك": Class("expense")}  # fmt: skip
_TERMS = {_words(t): c for key, terms in _EXACT.items() if (c := parse(key)) for t in terms.split("|")}

# Accounts that reduce their own section whatever the chart. Applied only once the type is known to match.
_CONTRA = [
    (r"\bمجمع (?:\w+ )?(?:استهلاك|اهلاك|اطفاء)|accumulated (depreciation|amorti[sz]ation|impairment)", "asset"),
    (r"^مخصص .*(ائتمان|مشكوك|ديون معدومه|تدني|هبوط|بضاعه|مخزون)|(allowance|provision) for .*(doubtful|credit loss|bad debt|obsole|inventor)", "asset"),
    (r"مردودات.*مبيعات|مسموحات.*مبيعات|خصم مسموح به|sales (returns|discount|allowance)|returns inwards?", "income"),
]  # fmt: skip

# Order matters: the first match wins, so what would mislead a later pattern comes first.
_HINTS = [
    ("asset_current", r"دفع(ه|ات) مقدمه.*مورد|مورد.*(دفع|مدين)|مدفوع.*مقدم|advance.* to .*(supplier|vendor)|prepaid|prepayment"),
    ("liability_current", r"دفع(ه|ات) مقدمه.*عملا|عملا.*(دفع|دائن)|ايراد.*(مقدم|مؤجل)|مقبوضات مقدم|(customer|client).*(advance|deposit)|advance.* from|unearned|deferred revenue"),
    ("liability_current", r"مستحق|accrued|accruals|payable|دائن|مورد|supplier|vendor|ضريب.*مخرجات|output vat|vat output|اوراق دفع|جزء متداول من|قر(و)?ض قصير|short term (loan|borrowing)|زكاه مستحق"),
    ("liability_non_current", r"قر(و)?ض طويل|طويل.* اجل|long term (loan|borrowing)|نهايه.*خدمه|end of service|منافع موظفين|lease liabilit|تزام.*(ايجار|تاجير)"),
    ("asset_non_current_contra", r"مجمع|accumulated (dep|amor)"),
    ("asset_current_contra", r"^مخصص .*(ائتمان|مشكوك|ديون|مخزون|بضاعه)|(allowance|provision) for .*(doubtful|credit|debt|inventor)"),
    ("equity", r"راس مال|احتياطي|ارباح (مبقاه|مدوره|محتجزه|مرحله)|خسائر متراكمه|جاري (مالك|شريك|شركاء)|مسحوبات|حقوق|capital|reserve|retained|drawings|equity|treasury"),
    ("expense_zakat_tax", r"مصروف.*زكاه|^زكاه|ضريبه دخل|zakat|income tax"),
    ("expense_finance", r"تمويل|فوائد|فائده|مرابحه|عمولات بنك|مصروفات بنك|مصاريف بنك|finance|interest|bank charge"),
    ("expense_cost_of_sales", r"تكلفه|تكاليف مباشره|مشتريات|cost of|cogs|purchases|\bdirect"),
    ("income_other", r"ايراد.*(اخري|متنوع|استثمار|عرضي)|ارباح بيع|مكاسب|other (income|revenue)|gain on"),
    ("income_revenue_contra", r"مردودات.*مبيعات|مسموحات.*مبيعات|خصم مسموح|sales (return|discount|allowance)"),
    ("income_revenue", r"ايراد|مبيعات|revenue|sales|income"),
    ("expense_selling", r"تسويق|دعايه|اعلان|عموله|بيعيه|توصيل|معارض|marketing|advertis|promotion|commission|selling|delivery"),
    ("expense_admin", r"ادار|عموميه|قرطاسيه|هاتف|admin|office|stationery|telephone"),
    ("expense_cost_of_sales", r"تشغيل|مباشر|انتاج|production|factory"),
    ("expense_admin", r"مصروف|مصاريف|رواتب|اجور|ايجارات|صيانه|كهرباء|expense|salar|wage|rent|utilities|maintenance|depreciation"),
    ("asset_non_current", r"غير متداول|ثابته|مباني|مبني|اراضي|ارض|معدات|سيارات|مركبات|اثاث|حاسب|اجهزه|عقار|غير ملموس|برامج|شهره|حق استخدام|مشروعات تحت|building|land|equipment|vehicle|furniture|computer|intangible|goodwill|software|right of use|\bvans?\b|\bcars?\b|truck|propert|plant|fixed"),
    ("asset_current", r"متداول|نقد|صندوق|بنك|مصرف|عهد|سلف|عملا|مدين|مخزون|بضاعه|اوراق قبض|ضريب.*مدخلات|cash|bank|petty|receivable|customer|debtor|inventor|stock|input vat|vat input|current"),
]  # fmt: skip
_HINTS = [(parse(k), re.compile(r)) for k, r in _HINTS]
_CONTRA = [(re.compile(p), t) for p, t in _CONTRA]
# Words that suit any type once the type is known
_TERM = [(re.compile(r"غير متداول|طويل.* اجل|non current|noncurrent|long term"), "non_current"), (re.compile(r"متداول|قصير.* اجل|current|short term"), "current")]  # fmt: skip


def exact(text: str, cell: bool = False) -> Class:
    """The class a phrase names outright, or nothing. `cell` is for the type column, not for an account's name."""
    words = _words(text)
    return _TERMS.get(words) or (cell and _CELL_ONLY.get(words)) or NOTHING


def offsets(name: str, kind: str | None) -> bool:
    text = _words(name)
    return any(kind == t and p.search(text) for p, t in _CONTRA)


# A name that contradicts where the file puts the account: (name, class in the file, likely class)
_DOUBTS = [
    (re.compile(r"^مخصص .*(ائتمان|مشكوك)|(allowance|provision) for .*(doubtful|credit loss|bad debt)"), "liability", "asset_current_contra"),
    (re.compile(r"مجمع (?:\w+ )?(?:استهلاك|اهلاك|اطفاء)|accumulated (depreciation|amorti[sz]ation)"), "liability", "asset_non_current_contra"),
    (re.compile(r"(مخصص|مكافاه|منافع|تعويض).*نهايه.*خدمه|end of service (benefit|provision)"), "liability_current", "liability_non_current"),
    (re.compile(r"جزء متداول|(?<!non )current portion"), "liability_non_current", "liability_current"),
    (re.compile(r"فائده|فوائد|تكاليف تمويل|\binterest\b|finance cost"), "expense_other", "expense_finance"),
]  # fmt: skip


def doubt(names: list[str], c: Class) -> str | None:
    """A likelier class when the name plainly disagrees with the file. Reported, never applied by itself."""
    for name in names:
        for pattern, wrong, likely in _DOUBTS:
            if wrong in (c.section, c.type) and pattern.search(_words(name)):
                return likely
    return None


def suggest(names: list[str], kind: str | None) -> str | None:
    """A likely class for an account or group, for a user to confirm. Never applied by itself."""
    text = " ".join(_words(n) for n in names if n)
    if kind in ("asset", "liability"):
        for pattern, term in _TERM:
            if pattern.search(text):
                return f"{kind}_{term}"
    for c, pattern in _HINTS:
        if (kind is None or c.type == kind) and pattern.search(text):
            return c.key
    return None
