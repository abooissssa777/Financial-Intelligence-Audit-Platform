"""Deterministic financial analysis on top of the statements: ratios, comparisons and what moved the profit.

Pure functions, like statements.py: no database and no AI. A measure that the figures cannot support is None and its
`limits` say why. Nothing is compared with an industry average, because the program holds none.
"""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from . import statements as st
from .lines import LINES, face_title

ZERO, HUNDRED = Decimal(0), Decimal(100)
# A measure that gets worse by this share of its earlier value is pointed out, and one that gets better is marked so
NOTABLE = Decimal("0.10")

BORROWINGS = ("loans_non_current", "loans_current", "lease_non_current", "lease_current")
# Current assets that do not turn into cash quickly, or at all
SLOW = ("inventory_cost", "inventory_allowance", "biological_current", "prepayments", "supplier_advances_gross", "supplier_advances_allowance")  # fmt: skip
DEPRECIATION = tuple(c for c in LINES if LINES[c].block == "profit_or_loss" and c.endswith(("_depreciation", "_rou")))
_block = lambda *blocks: tuple(c for c, x in LINES.items() if x.block in blocks)
_face = lambda *faces: tuple(c for c, x in LINES.items() if x.face in faces)
ASSETS, LIABILITIES = _block("non_current_assets", "current_assets"), _block("non_current_liabilities", "current_liabilities")
RESULT = _block("profit_or_loss")
SPLIT = {"receivables_gross", "trade_payables"}  # lines whose opposite balances are shown apart when a list is imported

LIMITS = {
    "annualised": (
        "حُوّلت نتيجة الفترة إلى أساس سنوي بضربها في {factor}. لا يراعي ذلك الموسمية، فالنتيجة ليست توقعًا للسنة.",
        "The result of the period is put on a yearly basis by multiplying it by {factor}. Seasonality is ignored, so it is not a forecast.",
    ),
    "not_annualised": ("محسوبة على نتيجة الفترة كما هي، فلا تُقارن بنسبة سنة كاملة.", "Uses the result of the period as it is, so it does not compare with a full-year ratio."),
    "average": ("المتوسط هو نصف مجموع رصيد بداية الفترة ونهايتها، ولا يعكس التقلب داخلها.", "The average is half the sum of the balances at the start and end, so swings within the period do not show."),
    "closing": ("محسوبة على رصيد نهاية الفترة، لا على المتوسط.", "Uses the balance at the end of the period, not the average."),
    "no_start": ("لا توجد أرصدة لبداية الفترة، فاستُخدم رصيد نهايتها بدل المتوسط.", "There are no balances for the start of the period, so the closing balance is used instead of the average."),
    "prior_no_start": ("لا توجد أرصدة لبداية فترة المقارنة، فاستُخدم فيها رصيد نهايتها بدل المتوسط.", "There are no balances for the start of the comparative period, so it uses the closing balance instead of the average."),
    "all_sales": ("تشمل الإيرادات المبيعات النقدية والآجلة لأن الميزان لا يفصل بينهما، والأرصدة تشمل ضريبة القيمة المضافة إن وجدت.", "Revenue includes cash and credit sales because the trial balance does not separate them, and the balances include any VAT."),
    "cost_not_purchases": ("استُخدمت تكلفة المبيعات بدل المشتريات الآجلة لأن الميزان لا يعرضها.", "Cost of sales stands in for credit purchases, which the trial balance does not show."),
    "no_depreciation": ("لا يوجد استهلاك أو إطفاء مرتبط ببنوده في القوائم، فالناتج يساوي الربح من العمليات.", "No depreciation or amortisation is linked to its lines, so this equals operating profit."),
    "partners": ("فُصلت أرصدة العملاء والموردين المعاكسة في إحدى الفترتين فقط، فالمقارنة بينهما تقريبية.", "Opposite customer and supplier balances are separated in only one of the two periods, so the comparison is approximate."),
    "unsplit": ("كشف أرصدة العملاء أو الموردين غير متوفر لبداية الفترة، فحُسب المتوسط على الرصيد الإجمالي قبل فصل الأرصدة المعاكسة.", "The customer or supplier list is not available for the start of the period, so the average uses the total balance before opposite balances are separated."),
    "no_revenue": ("لا توجد إيرادات في الفترة.", "There is no revenue in the period."),
    "no_cost": ("لا توجد تكلفة مبيعات في الفترة.", "There is no cost of sales in the period."),
    "no_balance": ("لا يوجد رصيد لهذا البند، فلا معنى للنسبة.", "This item has no balance, so the ratio has no meaning."),
    "no_current_liabilities": ("لا توجد التزامات متداولة.", "There are no current liabilities."),
    "no_equity": ("حقوق الملكية صفر أو سالبة، فلا معنى للنسبة.", "Equity is zero or negative, so the ratio has no meaning."),
    "no_finance_cost": ("لا توجد تكاليف تمويل في الفترة.", "There are no finance costs in the period."),
    "no_comparative": ("لا يوجد ميزان للفترة المقابلة من السنة السابقة.", "There is no trial balance for the same period of the previous year."),
}  # fmt: skip


@dataclass(frozen=True)
class Method:
    average: bool = True  # balances: average of the start and end of the period, otherwise the end
    annualise: bool = True  # returns and turnovers of a part of a year are put on a yearly basis


@dataclass(frozen=True)
class Part:
    """One amount a measure is made of."""

    title: tuple[str, str]
    lines: tuple[str, ...]
    basis: str = "flow"  # "flow", "end" or "average"


FLOW, END, AVERAGE = "flow", "end", "average"
PARTS = {
    "revenue": Part(("الإيرادات", "Revenue"), _face("revenue")),
    "cost_of_sales": Part(("تكلفة المبيعات", "Cost of sales"), _face("cost_of_sales")),
    "gross_profit": Part(("إجمالي الربح", "Gross profit"), _face("revenue", "cost_of_sales")),
    "operating_profit": Part(("الربح من العمليات", "Operating profit"), _face(*st.OPERATING)),
    "depreciation": Part(("الاستهلاك والإطفاء", "Depreciation and amortisation"), DEPRECIATION),
    "ebitda": Part(("الربح قبل التمويل والزكاة والاستهلاك", "EBITDA"), tuple(dict.fromkeys((*_face(*st.OPERATING), *DEPRECIATION)))),
    "net_profit": Part(("صافي الربح", "Net profit"), RESULT),
    "operating_expenses": Part(("المصروفات التشغيلية", "Operating expenses"), _face("selling", "admin", "credit_losses")),
    "finance_cost": Part(("تكاليف التمويل", "Finance costs"), _face("finance_cost")),
    "current_assets": Part(("الأصول المتداولة", "Current assets"), _block("current_assets"), END),
    "quick_assets": Part(("الأصول سريعة التحول إلى نقد", "Quick assets"), tuple(c for c in _block("current_assets") if c not in SLOW), END),
    "cash": Part(("النقد وما في حكمه", "Cash and cash equivalents"), ("cash",), END),
    "current_liabilities": Part(("الالتزامات المتداولة", "Current liabilities"), _block("current_liabilities"), END),
    "assets": Part(("إجمالي الأصول", "Total assets"), ASSETS, END),
    "liabilities": Part(("إجمالي الالتزامات", "Total liabilities"), LIABILITIES, END),
    "borrowings": Part(("القروض والتزامات الإيجار", "Loans and lease liabilities"), BORROWINGS, END),
    "equity": Part(("حقوق الملكية", "Equity"), _block("equity"), END),
    "assets_base": Part(("إجمالي الأصول", "Total assets"), ASSETS, AVERAGE),
    "equity_base": Part(("حقوق الملكية", "Equity"), _block("equity"), AVERAGE),
    "receivables_base": Part(("العملاء، بالصافي", "Trade receivables, net"), _face("receivables"), AVERAGE),
    "inventory_base": Part(("المخزون، بالصافي", "Inventories, net"), _face("inventory"), AVERAGE),
    "payables_base": Part(("الموردون", "Trade payables"), ("trade_payables",), AVERAGE),
}  # fmt: skip


COSTS = ("cost_of_sales", "operating_expenses", "depreciation", "finance_cost")  # shown as positive amounts


@dataclass
class Column:
    """One period with the amounts the measures need. `lacks_start` tells that an average was not possible."""

    amounts: dict[str, Decimal | None]
    days: int
    factor: Decimal  # periods of this length in a year
    lacks_start: bool = False
    unsplit: bool = False  # the average leaves out a split of customers or suppliers that one of its dates lacks


def _held(f: st.Figures, part: Part) -> Decimal:
    """A balance as the statement shows it: assets in debit, liabilities and equity in credit."""
    total = sum((f.position.get(c, ZERO) for c in part.lines), ZERO)
    if part.lines and LINES[part.lines[0]].block.endswith("assets"):
        return total
    return -total + (f.profit_ytd if LINES[part.lines[0]].block == "equity" else ZERO)


def column(p: st.Period, mapping: dict[str, str], days: int, months: int, method: Method) -> Column:
    r = st.results(p, mapping)
    end = st.figures(p.end, mapping)
    averaged = method.average and p.start is not None
    unsplit = False
    if averaged:
        pair = st.comparable(p.start, p.end)
        both = [st.figures(s, mapping) for s in pair]
        unsplit = len(pair[1].reclasses) < len(p.end.reclasses)
    out: dict[str, Decimal | None] = {}
    for key, part in PARTS.items():
        if part.basis == FLOW:
            if r is None:
                out[key] = None
            elif key == "ebitda":
                out[key] = st._sum(r, *st.OPERATING) - sum((r[c] for c in DEPRECIATION), ZERO)
            else:
                total = sum((r[c] for c in part.lines), ZERO)
                out[key] = -total if key in COSTS else total
        elif part.basis == AVERAGE and averaged:
            out[key] = sum((_held(f, part) for f in both), ZERO) / 2
        else:
            out[key] = _held(end, part)
    return Column(out, days, Decimal(12) / months, method.average and not averaged, unsplit)


# ---- the measures

Amounts = Callable[[str], Decimal]


@dataclass(frozen=True)
class Metric:
    key: str
    group: str
    unit: str  # "times", "percent", "days" or "amount"
    better: str | None  # "up", "down" or None when neither direction is good by itself
    title: tuple[str, str]
    formula: tuple[str, str]
    reading: tuple[str, str]  # what {value} says
    risk: tuple[str, str]
    parts: tuple[str, ...]
    work: Callable[[Amounts, Decimal, int], Decimal]
    needs: tuple[tuple[str, str], ...] = ()  # (part that must be above zero, the limit that says so)
    alarm: Callable[[Decimal], bool] | None = None  # true when the value itself is a warning
    negative: tuple[str, str] | None = None  # the reading of a value below zero, without its sign
    limits: tuple[str, ...] = ()
    annual: bool = False  # `work` uses the yearly factor


LOSS = lambda v: v < 0
METRICS = (
    Metric(
        "current_ratio", "liquidity", "times", "up", ("نسبة التداول", "Current ratio"),
        ("الأصول المتداولة ÷ الالتزامات المتداولة", "Current assets ÷ current liabilities"),
        ("الأصول المتداولة تعادل {value} مرة الالتزامات المتداولة.", "Current assets are {value} times current liabilities."),
        ("إذا قلّت عن 1 فالالتزامات المستحقة خلال سنة أكبر من الأصول المتداولة. وارتفاعها بسبب المخزون لا يعني توفر النقد.",
         "Below 1, what falls due within a year exceeds current assets. A high ratio made of inventory does not mean cash is available."),
        ("current_assets", "current_liabilities"), lambda a, f, d: a("current_assets") / a("current_liabilities"),
        (("current_liabilities", "no_current_liabilities"),), lambda v: v < 1,
    ),
    Metric(
        "quick_ratio", "liquidity", "times", "up", ("نسبة السيولة السريعة", "Quick ratio"),
        ("(الأصول المتداولة - المخزون - الأصول الحيوية - المدفوعات المقدمة ودفعات الموردين) ÷ الالتزامات المتداولة",
         "(Current assets - inventories - biological assets - prepayments and supplier advances) ÷ current liabilities"),
        ("الأصول سريعة التحول إلى نقد تعادل {value} مرة الالتزامات المتداولة.", "Quick assets are {value} times current liabilities."),
        ("إذا قلّت عن 1 فسداد الالتزامات المتداولة يعتمد على بيع المخزون أو تمويل جديد. وتعتمد كذلك على سرعة تحصيل العملاء.",
         "Below 1, paying current liabilities depends on selling inventory or on new funding. It also depends on how fast customers pay."),
        ("quick_assets", "current_liabilities"), lambda a, f, d: a("quick_assets") / a("current_liabilities"),
        (("current_liabilities", "no_current_liabilities"),), lambda v: v < 1,
    ),
    Metric(
        "cash_ratio", "liquidity", "times", "up", ("نسبة النقد", "Cash ratio"),
        ("النقد وما في حكمه ÷ الالتزامات المتداولة", "Cash and cash equivalents ÷ current liabilities"),
        ("النقد المتاح يعادل {value} مرة الالتزامات المتداولة.", "Cash is {value} times current liabilities."),
        ("انخفاضها يعني الاعتماد على التحصيل لسداد الالتزامات. وارتفاعها كثيرًا قد يعني نقدًا غير مستثمر.",
         "A low ratio means payments depend on collections. A very high one may mean idle cash."),
        ("cash", "current_liabilities"), lambda a, f, d: a("cash") / a("current_liabilities"),
        (("current_liabilities", "no_current_liabilities"),), LOSS,
    ),
    Metric(
        "working_capital", "liquidity", "amount", "up", ("رأس المال العامل", "Working capital"),
        ("الأصول المتداولة - الالتزامات المتداولة", "Current assets - current liabilities"),
        ("يبقى {value} من الأصول المتداولة بعد تغطية الالتزامات المتداولة.", "{value} of current assets is left after covering current liabilities."),
        ("إذا كان سالبًا فقد يصعب سداد الالتزامات في مواعيدها. وزيادته قد تكون من مخزون راكد أو عملاء متأخرين.",
         "When negative, paying on time may be difficult. An increase may come from slow inventory or late customers."),
        ("current_assets", "current_liabilities"), lambda a, f, d: a("current_assets") - a("current_liabilities"),
        alarm=LOSS, negative=("الالتزامات المتداولة تزيد عن الأصول المتداولة بمبلغ {value}.", "Current liabilities exceed current assets by {value}."),
    ),
    Metric(
        "gross_margin", "profitability", "percent", "up", ("هامش إجمالي الربح", "Gross profit margin"),
        ("إجمالي الربح ÷ الإيرادات", "Gross profit ÷ revenue"),
        ("من كل 100 من الإيرادات يبقى {value} بعد تكلفة المبيعات.", "Of every 100 of revenue, {value} is left after cost of sales."),
        ("تراجعه يشير إلى ارتفاع التكلفة أو انخفاض أسعار البيع أو تغير خليط المنتجات.", "A fall points to higher costs, lower prices or a different product mix."),
        ("gross_profit", "revenue"), lambda a, f, d: a("gross_profit") / a("revenue") * HUNDRED, (("revenue", "no_revenue"),), LOSS,
        ("تكلفة المبيعات أعلى من الإيرادات بمقدار {value} لكل 100 من الإيرادات.", "Cost of sales exceeds revenue by {value} for every 100 of revenue."),
    ),
    Metric(
        "operating_margin", "profitability", "percent", "up", ("هامش الربح من العمليات", "Operating profit margin"),
        ("الربح من العمليات ÷ الإيرادات", "Operating profit ÷ revenue"),
        ("من كل 100 من الإيرادات يبقى {value} بعد التكلفة ومصروفات التشغيل.", "Of every 100 of revenue, {value} is left after cost and operating expenses."),
        ("يشمل الإيرادات والمصروفات الأخرى وعكس المخصصات، وهي قد لا تتكرر.", "It includes other income and expenses and reversals of allowances, which may not recur."),
        ("operating_profit", "revenue"), lambda a, f, d: a("operating_profit") / a("revenue") * HUNDRED, (("revenue", "no_revenue"),), LOSS,
        ("خسارة من العمليات قدرها {value} لكل 100 من الإيرادات.", "An operating loss of {value} for every 100 of revenue."),
    ),
    Metric(
        "net_margin", "profitability", "percent", "up", ("هامش صافي الربح", "Net profit margin"),
        ("صافي الربح ÷ الإيرادات", "Net profit ÷ revenue"),
        ("من كل 100 من الإيرادات يبقى {value} ربحًا صافيًا.", "Of every 100 of revenue, {value} is net profit."),
        ("قد يتأثر ببنود غير متكررة، فراجع ما غيّر صافي الربح قبل الحكم.", "One-off items may affect it, so see what moved net profit before judging."),
        ("net_profit", "revenue"), lambda a, f, d: a("net_profit") / a("revenue") * HUNDRED, (("revenue", "no_revenue"),), LOSS,
        ("خسارة صافية قدرها {value} لكل 100 من الإيرادات.", "A net loss of {value} for every 100 of revenue."),
    ),
    Metric(
        "roa", "profitability", "percent", "up", ("العائد على الأصول", "Return on assets (ROA)"),
        ("صافي الربح ÷ إجمالي الأصول", "Net profit ÷ total assets"),
        ("كل 100 من الأصول تحقق {value} ربحًا صافيًا.", "Every 100 of assets earns {value} of net profit."),
        ("انخفاضه يعني أصولًا لا تحقق عائدًا كافيًا، أو أصولًا جديدة لم تبدأ الإنتاج.", "A fall means assets earn too little, or new assets are not producing yet."),
        ("net_profit", "assets_base"), lambda a, f, d: a("net_profit") * f / a("assets_base") * HUNDRED, (("assets_base", "no_balance"),), LOSS,
        ("خسارة صافية قدرها {value} لكل 100 من الأصول.", "A net loss of {value} for every 100 of assets."), annual=True,
    ),
    Metric(
        "roe", "profitability", "percent", "up", ("العائد على حقوق الملكية", "Return on equity (ROE)"),
        ("صافي الربح ÷ حقوق الملكية", "Net profit ÷ equity"),
        ("كل 100 من حقوق الملاك تحقق {value} ربحًا صافيًا.", "Every 100 of owners' equity earns {value} of net profit."),
        ("قد يرتفع بسبب توزيع الأرباح أو زيادة الديون، لا بسبب تحسن الأداء.", "It can rise because of dividends or more debt rather than better performance."),
        ("net_profit", "equity_base"), lambda a, f, d: a("net_profit") * f / a("equity_base") * HUNDRED, (("equity_base", "no_equity"),), LOSS,
        ("خسارة صافية قدرها {value} لكل 100 من حقوق الملاك.", "A net loss of {value} for every 100 of owners' equity."), annual=True,
    ),
    Metric(
        "ebitda", "profitability", "amount", "up", ("الربح قبل التمويل والزكاة والاستهلاك (EBITDA)", "EBITDA"),
        ("الربح من العمليات + الاستهلاك والإطفاء", "Operating profit + depreciation and amortisation"),
        ("ربح التشغيل قبل الاستهلاك والتمويل والزكاة هو {value}.", "Operating earnings before depreciation, finance and zakat are {value}."),
        ("لا يساوي النقد المحصل، ولا يراعي ما يلزم لاستبدال الأصول.", "It is not cash received, and it ignores what replacing assets costs."),
        ("operating_profit", "depreciation"), lambda a, f, d: a("operating_profit") + a("depreciation"),
        alarm=LOSS, negative=("خسارة تشغيلية قبل الاستهلاك والتمويل والزكاة قدرها {value}.", "An operating loss before depreciation, finance and zakat of {value}."),
    ),
    Metric(
        "inventory_turnover", "efficiency", "times", "up", ("معدل دوران المخزون", "Inventory turnover"),
        ("تكلفة المبيعات ÷ المخزون", "Cost of sales ÷ inventories"),
        ("يُباع المخزون ويُستبدل {value} مرة.", "Inventory is sold and replaced {value} times."),
        ("انخفاضه قد يعني مخزونًا راكدًا أو زيادة في الشراء عن حاجة البيع.", "A low figure may mean slow inventory or buying beyond what sells."),
        ("cost_of_sales", "inventory_base"), lambda a, f, d: a("cost_of_sales") * f / a("inventory_base"),
        (("cost_of_sales", "no_cost"), ("inventory_base", "no_balance")), annual=True,
    ),
    Metric(
        "receivables_turnover", "efficiency", "times", "up", ("معدل دوران العملاء", "Receivables turnover"),
        ("الإيرادات ÷ العملاء بالصافي", "Revenue ÷ trade receivables, net"),
        ("تُحصّل أرصدة العملاء {value} مرة.", "Customer balances are collected {value} times."),
        ("انخفاضه قد يعني تأخر التحصيل أو منح آجال أطول.", "A low figure may mean late collection or longer credit terms."),
        ("revenue", "receivables_base"), lambda a, f, d: a("revenue") * f / a("receivables_base"),
        (("revenue", "no_revenue"), ("receivables_base", "no_balance")), limits=("all_sales",), annual=True,
    ),
    Metric(
        "payables_turnover", "efficiency", "times", None, ("معدل دوران الموردين", "Payables turnover"),
        ("تكلفة المبيعات ÷ الموردون", "Cost of sales ÷ trade payables"),
        ("تُسدّد أرصدة الموردين {value} مرة.", "Supplier balances are paid {value} times."),
        ("ارتفاعه يعني سدادًا أسرع يستهلك النقد، وانخفاضه قد يعني تأخرًا يضر العلاقة مع الموردين.", "A high figure uses up cash; a low one may mean late payment that harms supplier relations."),
        ("cost_of_sales", "payables_base"), lambda a, f, d: a("cost_of_sales") * f / a("payables_base"),
        (("cost_of_sales", "no_cost"), ("payables_base", "no_balance")), limits=("cost_not_purchases",), annual=True,
    ),
    Metric(
        "dio", "efficiency", "days", "down", ("أيام بقاء المخزون (DIO)", "Days inventory outstanding (DIO)"),
        ("المخزون ÷ تكلفة المبيعات × أيام الفترة", "Inventories ÷ cost of sales × days in the period"),
        ("يبقى المخزون {value} يومًا قبل بيعه.", "Inventory stays {value} days before it is sold."),
        ("زيادتها تجمّد النقد في المخزون وترفع خطر التلف أو التقادم.", "More days tie cash up in inventory and raise the risk of spoilage or obsolescence."),
        ("inventory_base", "cost_of_sales"), lambda a, f, d: a("inventory_base") / a("cost_of_sales") * d,
        (("cost_of_sales", "no_cost"), ("inventory_base", "no_balance")),
    ),
    Metric(
        "dso", "efficiency", "days", "down", ("أيام تحصيل العملاء (DSO)", "Days sales outstanding (DSO)"),
        ("العملاء بالصافي ÷ الإيرادات × أيام الفترة", "Trade receivables, net ÷ revenue × days in the period"),
        ("يستغرق التحصيل من العملاء {value} يومًا في المتوسط.", "Customers take {value} days to pay on average."),
        ("زيادتها عن مدة الائتمان الممنوحة ترفع خطر عدم التحصيل.", "More days than the credit terms allow raise the risk of not collecting."),
        ("receivables_base", "revenue"), lambda a, f, d: a("receivables_base") / a("revenue") * d,
        (("revenue", "no_revenue"), ("receivables_base", "no_balance")), limits=("all_sales",),
    ),
    Metric(
        "dpo", "efficiency", "days", None, ("أيام سداد الموردين (DPO)", "Days payable outstanding (DPO)"),
        ("الموردون ÷ تكلفة المبيعات × أيام الفترة", "Trade payables ÷ cost of sales × days in the period"),
        ("تسدد الشركة لمورديها خلال {value} يومًا في المتوسط.", "The company pays its suppliers in {value} days on average."),
        ("قصرها يستهلك النقد، وطولها قد يعني تأخرًا عن مواعيد الاتفاق.", "Few days use up cash; many may mean paying later than agreed."),
        ("payables_base", "cost_of_sales"), lambda a, f, d: a("payables_base") / a("cost_of_sales") * d,
        (("cost_of_sales", "no_cost"), ("payables_base", "no_balance")), limits=("cost_not_purchases",),
    ),
    Metric(
        "ccc", "efficiency", "days", "down", ("دورة التحول النقدي", "Cash conversion cycle"),
        ("أيام المخزون + أيام التحصيل - أيام السداد", "Days of inventory + days of collection - days of payment"),
        ("يمر {value} يومًا بين دفع النقد للموردين وتحصيله من العملاء.", "{value} days pass between paying suppliers and collecting from customers."),
        ("طول الدورة يعني حاجة أكبر إلى النقد أو التمويل لتشغيل النشاط.", "A longer cycle needs more cash or funding to run the business."),
        ("inventory_base", "receivables_base", "payables_base", "revenue", "cost_of_sales"),
        lambda a, f, d: (a("inventory_base") - a("payables_base")) / a("cost_of_sales") * d + a("receivables_base") / a("revenue") * d,
        (("revenue", "no_revenue"), ("cost_of_sales", "no_cost")),
        negative=("تحصّل الشركة من عملائها قبل الدفع لمورديها بـ {value} يومًا.", "The company collects from customers {value} days before paying suppliers."),
        limits=("all_sales", "cost_not_purchases"),
    ),
    Metric(
        "debt_ratio", "solvency", "percent", "down", ("نسبة الالتزامات إلى الأصول", "Debt ratio"),
        ("إجمالي الالتزامات ÷ إجمالي الأصول", "Total liabilities ÷ total assets"),
        ("من كل 100 من الأصول {value} ممولة بالالتزامات، والباقي من الملاك.", "Of every 100 of assets, {value} is funded by liabilities and the rest by the owners."),
        ("ارتفاعها يزيد مخاطر السداد. وإذا تجاوزت 100% فالالتزامات أكبر من الأصول.", "A higher ratio raises repayment risk. Above 100%, liabilities exceed assets."),
        ("liabilities", "assets"), lambda a, f, d: a("liabilities") / a("assets") * HUNDRED, (("assets", "no_balance"),), lambda v: v > HUNDRED,
    ),
    Metric(
        "debt_to_equity", "solvency", "times", "down", ("الالتزامات إلى حقوق الملكية", "Debt to equity"),
        ("إجمالي الالتزامات ÷ حقوق الملكية", "Total liabilities ÷ equity"),
        ("الالتزامات تعادل {value} مرة حقوق الملكية.", "Liabilities are {value} times equity."),
        ("كلما ارتفعت زاد اعتماد الشركة على الدائنين مقارنة بالملاك.", "The higher it is, the more the company relies on creditors rather than owners."),
        ("liabilities", "equity"), lambda a, f, d: a("liabilities") / a("equity"), (("equity", "no_equity"),),
    ),
    Metric(
        "borrowings_to_equity", "solvency", "times", "down", ("القروض والإيجارات إلى حقوق الملكية", "Borrowings to equity"),
        ("(القروض + التزامات عقود الإيجار) ÷ حقوق الملكية", "(Loans + lease liabilities) ÷ equity"),
        ("القروض والتزامات الإيجار تعادل {value} مرة حقوق الملكية.", "Loans and lease liabilities are {value} times equity."),
        ("تقيس التمويل الذي له مواعيد سداد وتكلفة، دون الموردين والمستحقات.", "It covers funding with due dates and a cost, leaving out suppliers and accruals."),
        ("borrowings", "equity"), lambda a, f, d: a("borrowings") / a("equity"), (("equity", "no_equity"),),
    ),
    Metric(
        "interest_coverage", "solvency", "times", "up", ("تغطية تكاليف التمويل", "Interest coverage"),
        ("الربح من العمليات ÷ تكاليف التمويل", "Operating profit ÷ finance costs"),
        ("الربح من العمليات يغطي تكاليف التمويل {value} مرة.", "Operating profit covers finance costs {value} times."),
        ("إذا قلّت عن 1 فالربح من العمليات لا يكفي لتكاليف التمويل.", "Below 1, operating profit does not cover finance costs."),
        ("operating_profit", "finance_cost"), lambda a, f, d: a("operating_profit") / a("finance_cost"), (("finance_cost", "no_finance_cost"),), lambda v: v < 1,
        ("خسارة من العمليات تعادل {value} مرة تكاليف التمويل.", "An operating loss of {value} times finance costs."),
    ),
)  # fmt: skip
GROUPS = {
    "liquidity": ("السيولة", "Liquidity"), "profitability": ("الربحية", "Profitability"),
    "efficiency": ("كفاءة التشغيل", "Efficiency"), "solvency": ("الملاءة والمديونية", "Solvency"),
}  # fmt: skip


def _value(m: Metric, c: Column, method: Method) -> tuple[Decimal | None, list[str]]:
    """The measure, or None with the reason it has no meaning."""
    if any(c.amounts[k] is None for k in m.parts):
        return None, []
    reasons = [limit for part, limit in m.needs if c.amounts[part] <= 0]
    if reasons:
        return None, reasons
    return m.work(c.amounts.__getitem__, c.factor if method.annualise else Decimal(1), c.days), []


def change(now: Decimal | None, before: Decimal | None) -> tuple[Decimal | None, Decimal | None]:
    """Difference, and its percentage of the earlier amount. No percentage from zero or across a change of sign."""
    if now is None or before is None:
        return None, None
    share = (now - before) / abs(before) * HUNDRED if before and (now == 0 or (now > 0) == (before > 0)) else None
    return now - before, share


def row_change(kind: str, now: Decimal | None, before: Decimal | None, *, profit: bool) -> tuple[Decimal | None, Decimal | None]:
    """The change of one row of a statement. In profit or loss, an expense that grows has a positive percentage."""
    difference, share = change(now, before)
    if share is not None and kind == "line" and profit and before < 0:
        share = -share
    return difference, share


def _status(m: Metric, now: Decimal | None, before: Decimal | None) -> str:
    if now is None:
        return "none"
    if m.alarm and m.alarm(now):
        return "alarm"
    if m.better is None or before is None:
        return "neutral"
    gain = now - before if m.better == "up" else before - now
    if abs(gain) <= abs(before) * NOTABLE:
        return "steady"
    return "better" if gain > 0 else "worse"


def ratios(now: Column, before: Column | None, method: Method, partners_differ: bool = False) -> list[dict]:
    out = []
    for m in METRICS:
        value, limits = _value(m, now, method)
        earlier = _value(m, before, method)[0] if before else None
        difference, share = change(value, earlier)
        parts = [PARTS[k] for k in m.parts]
        if value is not None:
            if m.annual and now.factor != 1:
                limits.append("annualised" if method.annualise else "not_annualised")
            if any(p.basis == AVERAGE for p in parts):
                limits.append("no_start" if now.lacks_start else "average" if method.average else "closing")
                if before and before.lacks_start and not now.lacks_start:
                    limits.append("prior_no_start")
            limits += m.limits
            if m.key == "ebitda" and not now.amounts["depreciation"]:
                limits.append("no_depreciation")
            if now.unsplit and any(p.basis == AVERAGE and {*p.lines} & SPLIT for p in parts):
                limits.append("unsplit")
            if partners_differ and any(p.basis == END and {*p.lines} & SPLIT for p in parts):
                limits.append("partners")
            if before is None:
                limits.append("no_comparative")
        reading = m.negative if value is not None and value < 0 and m.negative else m.reading
        out.append({
            "key": m.key, "group": m.group, "unit": m.unit, "ar": m.title[0], "en": m.title[1],
            "formula": dict(zip(("ar", "en"), _with_basis(m, parts, now, method), strict=True)),
            "values": [value, earlier], "change": difference, "change_pct": share, "status": _status(m, value, earlier),
            "reading": None if value is None else {"ar": reading[0], "en": reading[1], "value": abs(value) if reading is m.negative else value},
            "risk": {"ar": m.risk[0], "en": m.risk[1]},
            "limits": [_limit(x, now.factor) for x in limits],
            "parts": [
                {"key": k, "ar": p.title[0], "en": p.title[1], "basis": _basis(p, now, method), "lines": list(p.lines),
                 "values": [now.amounts[k], before and before.amounts[k]]}
                for k, p in zip(m.parts, parts, strict=True)
            ],
        })  # fmt: skip
    return out


def _basis(p: Part, c: Column, method: Method) -> str:
    return END if p.basis == AVERAGE and (c.lacks_start or not method.average) else p.basis


def _with_basis(m: Metric, parts: list[Part], c: Column, method: Method) -> list[str]:
    """The formula as it was applied: averages and the yearly factor are part of it."""
    out = list(m.formula)
    if any(_basis(p, c, method) == AVERAGE for p in parts):
        out = [out[0] + "، بمتوسط الأرصدة", out[1] + ", on average balances"]
    if m.annual and c.factor != 1 and method.annualise:
        out = [f"{out[0]}، × {_plain(c.factor)} لتصبح سنوية", f"{out[1]}, × {_plain(c.factor)} for a full year"]
    return out


def _plain(v: Decimal) -> str:
    return f"{v.quantize(Decimal('0.01')).normalize():f}"


def _limit(code: str, factor: Decimal) -> dict:
    ar, en = (x.format(factor=_plain(factor)) for x in LIMITS[code])
    return {"code": code, "ar": ar, "en": en}


# ---- comparison of the statements, line by line


def comparison(now: list[dict], before: list[dict] | None, base: str) -> list[dict]:
    """Change against the earlier period, and each row as a share of the row `base` (revenue or total assets)."""
    earlier = {r["key"]: r for r in before or []}
    rows = [dict(r) for r in now]
    known = {r["key"] for r in rows}
    at = 0
    for r in before or []:  # a row only the earlier period has
        if r["key"] in known:
            at = next(i for i, x in enumerate(rows) if x["key"] == r["key"]) + 1
        else:
            rows.insert(at, r | {"value": None if r["kind"] == "heading" else ZERO})
            at += 1
    whole = [next((r["value"] for r in x if r["key"] == base), None) for x in (now, before or [])]
    for r in rows:
        if r["kind"] == "heading":
            r |= {"values": [None, None], "change": None, "change_pct": None, "shares": [None, None]}
        else:
            other = None if before is None else earlier[r["key"]]["value"] if r["key"] in earlier else ZERO
            values = [r["value"], other]
            difference, share = row_change(r["kind"], *values, profit=base == "revenue")
            shares = [v / w * HUNDRED if v is not None and w and w > 0 else None for v, w in zip(values, whole, strict=True)]
            r |= {"values": values, "change": difference, "change_pct": share, "shares": shares}
        del r["value"]
    return rows


# What carries net profit from one period to the next, in the order of the statement
STEPS = (("revenue",), ("cost_of_sales",), ("biological_gain",), ("selling",), ("admin",), ("credit_losses",), ("other_income", "other_expenses"), ("finance_income", "finance_cost"), ("associates_share",), ("zakat",))  # fmt: skip
_JOINT = {"other_income": ("إيرادات ومصروفات أخرى", "Other income and expenses"), "finance_income": ("التمويل، بالصافي", "Finance, net")}


def bridge(now: st.Period, before: st.Period | None, mapping: dict[str, str]) -> dict | None:
    """The change in net profit split by line. The steps add up to it exactly."""
    r, e = st.results(now, mapping), before and st.results(before, mapping)
    if r is None or not e:
        return None
    steps = []
    for faces in STEPS:
        lines = _face(*faces)
        effect = sum((r[c] - e[c] for c in lines), ZERO)
        if effect:
            title = _JOINT.get(faces[0]) or face_title(faces[0])
            steps.append({"key": faces[0], "ar": title[0], "en": title[1], "effect": effect, "lines": list(lines)})
    return {"before": sum(e.values(), ZERO), "now": sum(r.values(), ZERO), "steps": steps}


def headline(now: Column, before: Column | None) -> list[dict]:
    """The amounts the dashboard leads with."""
    out = []
    keys = ("revenue", "cost_of_sales", "gross_profit", "operating_expenses", "ebitda", "net_profit", "assets", "liabilities", "equity", "cash", "working_capital")  # fmt: skip
    for k in keys:
        part = WORKING_CAPITAL if k == "working_capital" else PARTS[k]
        values = [c and _amount(c, k) for c in (now, before)]
        difference, share = change(*values)
        out.append({
            "key": k, "ar": part.title[0], "en": part.title[1], "basis": part.basis, "lines": list(part.lines),
            "values": values, "change": difference, "change_pct": share,
        })  # fmt: skip
    return out


WORKING_CAPITAL = Part(("رأس المال العامل", "Working capital"), _block("current_assets", "current_liabilities"), END)


def _amount(c: Column, key: str) -> Decimal | None:
    if key == "working_capital":
        return c.amounts["current_assets"] - c.amounts["current_liabilities"]
    return c.amounts[key]
