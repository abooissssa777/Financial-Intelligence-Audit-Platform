"""The allowance for doubtful debts as an Excel report that explains itself: the matrix, each customer, and where the rates come from."""

from decimal import Decimal

from openpyxl.styles import Alignment, Border, PatternFill
from openpyxl.utils import get_column_letter as at

from .brand import Brand
from .calculation_file import CalculationBook
from .statement_file import _DOUBLE, _THIN

D, ZERO = Decimal, Decimal(0)
_T = {
    "ar": {
        "file": "مخصص الديون المشكوك فيها {end}.xlsx", "matrix": "المخصص المطلوب", "ageing": "أعمار الديون", "moves": "حركة الأعمار", "method": "طريقة الاحتساب",
        "as_at": "كما في {end}", "title": "احتساب مخصص الديون المشكوك فيها", "head": ("أيام التأخر", "المستحق على العملاء", "نسبة الخسارة %", "المخصص", "ملاحظة"),
        "not_due": "غير مستحق بعد", "days": "من {first} إلى {last} يومًا", "over": "أكثر من {before} يومًا", "own": "عملاء بنسبة خاصة", "total": "الإجمالي",
        "recorded": "المخصص المسجل في الميزان", "difference": "الفرق: المطلوب - المسجل", "more": "المسجل أقل من المطلوب", "enough": "المسجل يغطي المطلوب",
        "agree": "مطابقة الأعمار مع ميزان المراجعة", "listed": "صافي أرصدة العملاء في كشف الأعمار", "credits": "منها عملاء أرصدتهم دائنة (لا مخصص عليهم)", "books": "رصيد العملاء في الميزان", "gap": "الفرق",
        "customer": "العميل", "balance": "الرصيد", "as_listed": "كما في الكشف", "settled": "بعد خصم الدائن من الأقدم", "kind": "المعاملة", "matrix_kind": "حسب أيام التأخر", "own_kind": "نسبة خاصة", "credit_kind": "دائن",
        "ageing_sub": "المبالغ بعد «{settled}» هي التي تدخل في الاحتساب", "moves_sub": "ما كان في كل فئة، وما بقي منه بلا سداد وانتقل إلى الفئة التالية بعد شهر", "month": "الشهر", "from_to": "من {a} إلى {b}",
        "was": "كان في\n{band}", "moved": "انتقل إلى\n{band}", "roll": "نسبة الانتقال %", "loss": "نسبة الخسارة %", "after": "الخسارة بعد التعثر %", "forward": "تعديل التوقعات المستقبلية %", "band": "الفئة", "source": "مصدر النسب",
    },
    "en": {
        "file": "Doubtful debts allowance {end}.xlsx", "matrix": "Allowance needed", "ageing": "Ageing", "moves": "Movement between bands", "method": "Method",
        "as_at": "As at {end}", "title": "Allowance for doubtful debts", "head": ("Days overdue", "Owed by customers", "Loss rate %", "Allowance", "Note"),
        "not_due": "Not due yet", "days": "{first} to {last} days", "over": "Over {before} days", "own": "Customers with a rate of their own", "total": "Total",
        "recorded": "Allowance in the books", "difference": "Difference: needed - recorded", "more": "The books hold less than needed", "enough": "The books cover what is needed",
        "agree": "Ageing against the trial balance", "listed": "Net customer balances in the ageing", "credits": "Of which customers in credit (no allowance)", "books": "Customers in the trial balance", "gap": "Difference",
        "customer": "Customer", "balance": "Balance", "as_listed": "as listed", "settled": "after credits settle the oldest", "kind": "Treatment", "matrix_kind": "By days overdue", "own_kind": "Own rate", "credit_kind": "In credit",
        "ageing_sub": "The amounts “{settled}” are the ones used", "moves_sub": "What stood in each band, and what of it was still unpaid in the next band a month later", "month": "Month", "from_to": "{a} to {b}",
        "was": "In\n{band}", "moved": "Moved to\n{band}", "roll": "Share that moved %", "loss": "Loss rate %", "after": "Loss after default %", "forward": "Forward-looking adjustment %", "band": "Band", "source": "Where the rates come from",
    },
}  # fmt: skip
METHODS = {
    "experience": [
        ("نسبة الخسارة لكل فئة كتبها المستخدم من خبرته، ولا يقترح البرنامج أي نسبة.", "A user typed the loss rate of each band from experience. The program proposes none."),
        ("المخصص = المستحق في كل فئة × نسبتها.", "Allowance = what is owed in each band × its rate."),
    ],
    "history": [
        ("نسبة الانتقال = ما بقي بلا سداد وانتقل إلى الفئة التالية بعد شهر ÷ ما كان في الفئة، لكل الأشهر المتاحة معًا، ومن كل عميل على حدة.", "Share that moved = what was still unpaid in the next band a month later ÷ what stood in the band, over all the months available and customer by customer."),
        ("نسبة الخسارة = حاصل ضرب نسب الانتقال من الفئة حتى آخر فئة × الخسارة بعد التعثر × (1 + تعديل التوقعات المستقبلية). ولا تزيد على 100%.", "Loss rate = the shares that moved, multiplied from the band to the last one × loss after default × (1 + forward-looking adjustment). No rate passes 100%."),
        ("الخسارة بعد التعثر وتعديل التوقعات أدخلهما المستخدم.", "A user entered the loss after default and the forward-looking adjustment."),
        ("المخصص = المستحق في كل فئة × نسبتها.", "Allowance = what is owed in each band × its rate."),
    ],
}  # fmt: skip
SHARED = [
    ("الطريقة هي مصفوفة المخصصات التي يسمح بها المعيار الدولي للتقرير المالي 9 (الفقرة ب5.5.35) للذمم التجارية.", "The method is the provision matrix that IFRS 9 (paragraph B5.5.35) allows for trade receivables."),
    ("ما دفعه العميل زيادة أو لم يُطابق مع فاتورة يُخصم من أقدم مبالغه.", "What a customer paid in excess, or that is not matched to an invoice, settles the oldest amounts."),
    ("العملاء الذين أرصدتهم دائنة لا مخصص عليهم.", "Customers in credit need no allowance."),
    ("العميل الذي له نسبة خاصة يُحسب مخصصه على رصيده كله، ولا يدخل في فئات التأخر.", "A customer with a rate of their own is taken out of the bands, and the rate applies to the whole balance."),
    ("هذا احتساب فقط، ولم يُسجل أي قيد في الحسابات.", "This is a calculation only. Nothing is posted to the accounts."),
]  # fmt: skip


def band_name(t: dict, b: dict) -> str:
    if b["first"] is None:
        return t["not_due"]
    return t["over"].format(before=b["first"] - 1) if b["last"] is None else t["days"].format(**b)


def explained(method: str) -> list[tuple[str, str]]:
    return [SHARED[0], *METHODS[method], *SHARED[1:]]


def doubtful_workbook(company, found: dict, lang: str, brand: Brand) -> tuple[str, bytes]:
    b, a = CalculationBook(company, found, lang, brand), _T[lang]
    bands, count = found["bands"], len(found["bands"])
    names = [band_name(a, x) for x in bands]
    ws = b.sheet(a["matrix"], a["title"], a["as_at"].format(**found), (48, 24, 18, 22, 60), wide=True, exact=True)

    # Each customer: as listed, then what remains once credits settle the oldest amounts
    detail = b.sheet(a["ageing"], a["ageing"], a["ageing_sub"].format(settled=a["settled"]), (46, *(16,) * (count + 1), 20, *(16,) * count), wide=True, exact=True)
    r = top = b.head(detail, [a["customer"], *(f"{x}\n{a['as_listed']}" for x in names), a["balance"], a["kind"], *(f"{x}\n{a['settled']}" for x in names)])
    detail.row_dimensions[r].height = 62
    first, balance, last = "B", at(count + 2), at(count + 1)
    own = {s["name"] for s in found["specific"]}
    rows_of: dict[str, list[int]] = {}
    totals = [ZERO] * (2 * count + 1)
    for c in found["customers"]:
        r += 1
        amounts, whole = [D(x) for x in c["amounts"]], D(c["balance"])
        b.text(detail, r, 1, c["name"])
        for n, x in enumerate(amounts):
            b.exact(detail, r, n + 2, x)
            totals[n] += x
        b.formula(detail, r, count + 2, f"=SUM({first}{r}:{last}{r})", whole)
        totals[count] += whole
        kind = "credit_kind" if whole <= 0 else "own_kind" if c["name"] in own else "matrix_kind"
        b.text(detail, r, count + 3, a[kind])
        if kind == "own_kind":
            rows_of.setdefault(c["name"], []).append(r)
        if kind != "matrix_kind":
            continue
        credit = -sum((x for x in amounts if x < 0), ZERO)
        for n in reversed(range(count)):
            here, older = at(n + 2), f"SUMIF({at(n + 3)}{r}:{last}{r},\">0\")" if n + 1 < count else "0"
            owed = max(amounts[n], ZERO)
            left = owed - min(owed, credit)
            credit -= owed - left
            formula = f"=MAX(0,MAX(0,{here}{r})-MAX(0,-SUMIF({first}{r}:{last}{r},\"<0\")-{older}))"
            b.formula(detail, r, count + 4 + n, formula, left)
            totals[count + 1 + n] += left
    end = r
    b.text(detail, r + 1, 1, a["total"], bold=True)
    for n, x in enumerate(totals):
        letter = at(n + 2 + (n > count))
        b.formula(detail, r + 1, detail[f"{letter}1"].column, f"=SUM({letter}{top + 1}:{letter}{end})", x, True)
    detail.auto_filter.ref = f"A{top}:{at(2 * count + 3)}{end}"
    sheet = f"'{a['ageing']}'!"

    loss_at = _moves(b, a, found, names) if found["method"] == "history" else None

    # The matrix
    r = b.head(ws, a["head"])
    start, owed, needed = r + 1, ZERO, ZERO
    for n, x in enumerate(bands):
        r += 1
        amount, rate = D(x["amount"]), D(x["rate"] or 0)
        b.text(ws, r, 1, names[n])
        b.formula(ws, r, 2, f"={sheet}{at(count + 4 + n)}{end + 1}", amount)
        if loss_at and x["rate"] is not None:
            b.formula(ws, r, 3, f"={loss_at[n]}", rate)
        else:
            b.exact(ws, r, 3, rate if x["rate"] is not None else None)
        ws.cell(r, 3).number_format = "0.00##"
        b.formula(ws, r, 4, f"=ROUND(B{r}*C{r}/100,2)", D(x["allowance"] or 0))
        owed, needed = owed + amount, needed + D(x["allowance"] or 0)
    if found["specific"]:
        r += 1
        b.text(ws, r, 1, a["own"], bold=True, color=b.shades["main"])
    for x in found["specific"]:
        r += 1
        b.text(ws, r, 1, x["name"], indent=1)
        b.formula(ws, r, 2, "=" + "+".join(f"{sheet}{balance}{n}" for n in rows_of[x["name"]]), D(x["balance"]))
        b.exact(ws, r, 3, D(x["rate"]))
        ws.cell(r, 3).number_format = "0.00##"
        b.formula(ws, r, 4, f"=ROUND(B{r}*C{r}/100,2)", D(x["allowance"]))
        b.note(ws, r, 5, x["note"], 60)
        owed, needed = owed + D(x["balance"]), needed + D(x["allowance"])
    r += 1
    b.text(ws, r, 1, a["total"], bold=True)
    for c, v in ((2, owed), (4, needed)):
        b.formula(ws, r, c, f"=SUM({at(c)}{start}:{at(c)}{r - 1})", v, True)
    for c in range(1, 5):
        ws.cell(r, c).border, ws.cell(r, c).fill = Border(top=_THIN, bottom=_DOUBLE), PatternFill("solid", fgColor=b.shades["soft"])
    total, result = r, found["result"]
    r += 2
    b.text(ws, r, 1, a["recorded"])
    b.exact(ws, r, 4, D(result["recorded"]))
    b.text(ws, r + 1, 1, a["difference"], bold=True)
    difference = D(result["difference"])
    b.formula(ws, r + 1, 4, f"=D{total}-D{r}", difference, True)
    b.formula(ws, r + 1, 5, f'=IF(D{r + 1}>0,"{a["more"]}","{a["enough"]}")', a["more" if difference > 0 else "enough"])
    r = b.section(ws, a["agree"])
    lines = [("listed", f"={sheet}{balance}{end + 1}", D(found["total"])), ("credits", f"=SUMIF({sheet}{balance}{top + 1}:{balance}{end},\"<0\")", -D(found["credits"])), ("books", None, D(found["control"]))]
    for k, formula, value in lines:
        b.text(ws, r, 1, a[k])
        if formula:
            b.formula(ws, r, 2, formula, value)
        else:
            b.exact(ws, r, 2, value)
        r += 1
    b.text(ws, r, 1, a["gap"], bold=True)
    b.formula(ws, r, 2, f"=B{r - 3}-B{r - 1}", D(found["total"]) - D(found["control"]), True)
    if found["source"]:
        b.text(ws, r + 2, 1, a["source"], bold=True)
        b.note(ws, r + 3, 1, found["source"], 48)
    b.explain(a["method"], a["method"], [b.say(x) for x in explained(found["method"])])
    return a["file"].format(**found), b.content()


def _moves(b: CalculationBook, a: dict, found: dict, names: list[str]) -> list[str]:
    """The months behind the calculated rates. Returns the cell of each band's rate."""
    h, count = found["history"], len(names)
    ws = b.sheet(a["moves"], a["moves"], a["moves_sub"], (40, *(18,) * (2 * count - 2)), wide=True, exact=True)
    heads = [x for n in range(count - 1) for x in (a["was"].format(band=names[n]), a["moved"].format(band=names[n + 1]))]
    r = top = b.head(ws, [a["month"], *heads])
    ws.row_dimensions[r].height = 46
    for m in h["months"]:
        r += 1
        b.text(ws, r, 1, a["from_to"].format(a=m["from"], b=m["to"]))
        for n, s in enumerate(m["steps"]):
            b.exact(ws, r, 2 * n + 2, D(s["owed"]))
            b.exact(ws, r, 2 * n + 3, D(s["moved"]))
    r += 1
    total = r
    b.text(ws, r, 1, a["total"], bold=True)
    for n, s in enumerate(h["steps"]):
        for c, v in ((2 * n + 2, s["owed"]), (2 * n + 3, s["moved"])):
            b.formula(ws, r, c, f"=SUM({at(c)}{top + 1}:{at(c)}{r - 1})", D(v), True)
    r += 2
    b.text(ws, r, 1, a["after"])
    b.exact(ws, r, 2, D(found["after_default"]))
    b.text(ws, r + 1, 1, a["forward"])
    b.exact(ws, r + 1, 2, D(found["forward"]))
    after, forward = f"$B${r}", f"$B${r + 1}"
    r += 3
    for c, x in enumerate((a["band"], a["roll"], a["loss"]), 1):
        b.text(ws, r, c, x, bold=True).alignment = Alignment(horizontal="center" if c > 1 else None)
    out = []
    for n, x in enumerate(found["bands"]):
        r += 1
        b.text(ws, r, 1, names[n])
        if n < count - 1 and h["steps"][n]["rate"] is not None:
            b.formula(ws, r, 2, f"=ROUND({at(2 * n + 3)}{total}*100/{at(2 * n + 2)}{total},4)", D(h["steps"][n]["rate"]))
            ws.cell(r, 2).number_format = "0.00##"
        if x["rate"] is not None:
            chance = "".join(f"*{at(2 * k + 3)}{total}/{at(2 * k + 2)}{total}" for k in range(n, count - 1))
            b.formula(ws, r, 3, f"=ROUND(MIN(MAX({after}*(1+{forward}/100){chance},0),100),4)", D(x["rate"]))
            ws.cell(r, 3).number_format = "0.00##"
        out.append(f"'{a['moves']}'!C{r}")
    return out
