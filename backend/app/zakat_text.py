"""The wording of the zakat calculation, so the page, the PDF and the Excel file explain each step in the same words."""

from decimal import Decimal

Pair = tuple[str, str]

TREATMENTS = {
    "deduct": ("يُحسم من الوعاء", "Deducted"), "keep": ("لا يُحسم", "Not deducted"), "equity": ("يضاف كاملًا", "Added in full"),
    "long": ("يضاف في حدود المحسوم", "Added up to what is deducted"), "current": ("لا يضاف بذاته", "Not added by itself"),
}  # fmt: skip
BLOCKS = {
    "non_current_assets": ("أصول غير متداولة", "Non-current assets"), "current_assets": ("أصول متداولة", "Current assets"), "equity": ("حقوق الملكية", "Equity"),
    "allowance": ("مخصصات", "Provisions"), "non_current_liabilities": ("التزامات غير متداولة", "Non-current liabilities"),
    "current_liabilities": ("التزامات متداولة", "Current liabilities"),
}  # fmt: skip
SOURCES = [
    (("اللائحة التنفيذية لجباية الزكاة 1445هـ (القرار الوزاري 1007)", "Implementing regulation for zakat collection, 1445H (Ministerial Resolution 1007)"), "https://www.zatca.gov.sa/ar/RulesRegulations/Taxes/Documents/ZakatRegulation_1445.pdf"),
    (("الدليل العام للزكاة 1445هـ", "General zakat guideline, 1445H"), "https://zatca.gov.sa/en/HelpCenter/guidelines/Documents/Zakat-General-Guideline-Zakat-Collection-1445AH.pdf"),
]  # fmt: skip

# key: title, article, how it is worked out
STEPS = {
    "equity": (("حقوق الملكية وما في حكمها", "Equity and what counts as equity"), "23، 24", ("رأس المال والاحتياطيات والأرباح المبقاة وربح الفترة والمخصصات، كما في نهاية الفترة", "Capital, reserves, retained earnings, the profit of the period and provisions, at the end of the period")),
    "long": (("الالتزامات غير المتداولة وما في حكمها", "Non-current liabilities and the like"), "29", ("القروض الطويلة والتزامات الإيجار ونهاية الخدمة وما اختير إضافته معها", "Long-term loans, leases, end of service and what was chosen to be added with them")),
    "excluded": (("يُستبعد: ما يقابل أصولًا غير متداولة لم تُحسم", "Less: what finances non-current assets that are not deducted"), "25 (2)", ("الأصول غير المتداولة غير المحسومة ÷ إجمالي الأصول غير المتداولة × الالتزامات غير المتداولة، ولا يزيد على قيمة تلك الأصول", "Non-current assets not deducted ÷ all non-current assets × non-current liabilities, and no more than those assets")),
    "current_added": (("يضاف: ما يقابل أصولًا متداولة حُسمت", "Plus: what finances current assets that are deducted"), "25 (3)", ("الأصول المتداولة المحسومة ÷ إجمالي الأصول المتداولة × الالتزامات المتداولة، ولا يزيد على قيمة تلك الأصول", "Current assets deducted ÷ all current assets × current liabilities, and no more than those assets")),
    "current_excess": (("يضاف: زيادة الالتزامات المتداولة على الأصول المتداولة", "Plus: current liabilities above current assets"), "29", ("تُعامل الزيادة كأنها موّلت أصولًا غير متداولة", "The excess is treated as having financed non-current assets")),
    "deducted": (("الأصول المحسومة من الوعاء", "Assets deducted from the base"), "26", ("الأصول الثابتة وما في حكمها، وما اختير حسمه", "Fixed assets and the like, and what was chosen to be deducted")),
    "liabilities": (("الالتزامات المضافة إلى الوعاء", "Liabilities added to the base"), "25 (4)", ("مجموع ما سبق، ولا يزيد على الأصول المحسومة", "The sum of the above, and no more than the assets deducted")),
    "book_profit": (("صافي الربح الدفتري بعد الزكاة", "Book net profit after zakat"), "23 (3)", ("من قائمة الربح أو الخسارة", "From the statement of profit or loss")),
    "adjustments": (("تعديلات الربح", "Profit adjustments"), "62-65", ("المصروفات غير المقبولة وغيرها، من ورقة «تعديلات الربح»", "Expenses that are not accepted and others, from “Profit adjustments”")),
    "adjusted_profit": (("صافي الربح المعدل", "Adjusted net profit"), "23 (3)", ("صافي الربح الدفتري + تعديلات الربح", "Book net profit + adjustments")),
    "base": (("الوعاء قبل الحدود", "Base before the limits"), "23، 26", ("حقوق الملكية + الالتزامات المضافة + تعديلات الربح - الأصول المحسومة", "Equity + liabilities added + profit adjustments - assets deducted")),
    "undeducted": (("الأصول غير المحسومة", "Assets not deducted"), "27", ("إجمالي الأصول - الأصول المحسومة", "All assets - assets deducted")),
    "minimum": (("الحد الأدنى", "Minimum"), "27", ("ينطبق إذا قل الوعاء عن الربح المعدل: الأقل من (الأصول غير المحسومة + تعديلات الربح) وصافي الربح المعدل", "Applies when the base is below adjusted profit: the lower of (assets not deducted + adjustments) and adjusted net profit")),
    "maximum": (("الحد الأعلى", "Maximum"), "28", ("حقوق الملكية وما في حكمها + تعديلات الربح", "Equity and what counts as equity + profit adjustments")),
    "final": (("الوعاء الزكوي", "Zakat base"), "27، 28", ("الوعاء بعد تطبيق الحدين", "The base after both limits")),
    "share": (("حصة السعوديين ومن في حكمهم %", "Share of Saudi partners and those treated alike %"), "", ("حصة غير السعوديين تخضع لضريبة الدخل، ولا تدخل في الزكاة", "The share of non-Saudi partners is subject to income tax, not zakat")),
    "saudi_base": (("الوعاء الخاضع للزكاة", "Base subject to zakat"), "", ("الوعاء الزكوي × الحصة", "Zakat base × share")),
    "days": (("أيام الفترة", "Days in the period"), "15", ("من أول يوم إلى آخر يوم", "From the first day to the last")),
    "zakat": (("الزكاة المستحقة", "Zakat due"), "15", ("الوعاء الخاضع × 2.5% × أيام الفترة ÷ 354", "Base subject to zakat × 2.5% × days ÷ 354")),
}  # fmt: skip
RULES = [
    ("طُبقت لائحة جباية الزكاة الصادرة بالقرار الوزاري 1007 بتاريخ 19/8/1445هـ، على السنوات المالية التي تبدأ من 1/1/2024.", "The zakat collection regulation of Ministerial Resolution 1007 dated 19/08/1445H applies, for financial years starting from 1/1/2024."),
    ("النسبة 2.5% للسنة الهجرية (354 يومًا)، وتزيد بعدد الأيام للسنة الميلادية (المادة 15).", "The rate is 2.5% for a Hijri year of 354 days, and rises with the days of a Gregorian year (Article 15)."),
    ("تُستخدم أرصدة نهاية الفترة، لا المتوسطات (المادة 17).", "Balances at the end of the period are used, not averages (Article 17)."),
    ("تعامل المخصصات معاملة حقوق الملكية، إلا مخصص نهاية الخدمة والإجازات فمن الالتزامات غير المتداولة (المادة 24).", "Provisions count as equity, except end of service and leave, which are non-current liabilities (Article 24)."),
    ("إذا تعارض الحد الأدنى مع الحد الأعلى أُخذ بالحد الأعلى، لأن الدليل العام ينص على اعتباره مطلقًا. ولا يذكر الدليل مثالًا لهذه الحالة، فراجعها مع مستشارك الزكوي إن ظهرت.", "Where the minimum is above the maximum, the maximum is used, as the general guideline calls it absolute. The guideline gives no example of this case, so check it with a zakat adviser if it arises."),
    ("هذا احتساب مساعد مبني على ما أكده المستخدم من معاملة لكل بند، وليس إقرارًا زكويًا.", "This is a supporting calculation, based on the treatment users confirmed for each item. It is not a zakat return."),
]  # fmt: skip


def notes(found: dict) -> list[Pair]:
    """What a reader has to know about this result in particular."""
    r, out = found["result"], []
    if r["limit"] == "minimum":
        out.append(("الوعاء أقل من صافي الربح المعدل، فطُبق الحد الأدنى.", "The base was below adjusted net profit, so the minimum applies."))
        if Decimal(found["dividends"]):
            out.append(("وُزعت أرباح خلال الفترة. المادة 37 تستثني الحد الأدنى من عدم إضافة الأرباح الموزعة، فراجع أثرها مع مستشارك الزكوي.", "Dividends were paid in the period. Article 37 excepts the minimum from leaving them out, so check their effect with a zakat adviser."))
    if r["limit"] == "maximum":
        out.append(("طُبق الحد الأعلى للوعاء.", "The maximum applies."))
    if r["conflict"]:
        out.append(("الحد الأدنى هنا أكبر من الحد الأعلى، ولا يذكر دليل الهيئة هذه الحالة صراحة. راجعها مع مستشارك الزكوي.", "The minimum is above the maximum here, a case the authority's guideline does not settle. Check it with a zakat adviser."))
    if r["limit"] == "none":
        out.append(("لا يوجد وعاء زكوي موجب لهذه الفترة.", "There is no positive zakat base for this period."))
    return out


def steps(found: dict) -> list[dict]:
    """The result line by line, for the page."""
    values = found["result"] | {"share": found["saudi_share"], "days": str(found["days"])}
    return [
        {"key": k, "ar": t[0], "en": t[1], "article": article, "why_ar": why[0], "why_en": why[1], "value": values[k]}
        for k, (t, article, why) in STEPS.items()
    ]
