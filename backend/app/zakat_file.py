"""The zakat calculation as an Excel report that explains itself: the steps, the rows of the balance sheet, and their accounts."""

from decimal import Decimal

from .brand import Brand
from .calculation_file import CalculationBook
from .zakat_text import BLOCKS, RULES, SOURCES, STEPS, TREATMENTS, notes

D, ZERO = Decimal, Decimal(0)
_T = {
    "ar": {
        "file": "احتساب الزكاة {end}.xlsx", "calc": "احتساب الزكاة", "items": "البنود", "accounts": "الحسابات", "adjust": "تعديلات الربح", "rules": "القواعد والمصادر",
        "span": "للفترة من {start} إلى {end}، وعدد أيامها {days}", "estimate": "تقدير حتى تاريخه: السنة المالية لم تنته",
        "head": ("البيان", "المبلغ", "المادة", "كيف حُسب"), "na": "لا ينطبق",
        "item_head": ("البند", "القسم", "الرصيد في الميزان", "المعاملة", "الجزء المشمول", "يضاف كاملًا", "يضاف في حدود المحسوم", "التزامات متداولة", "أصول غير متداولة", "منها محسوم", "أصول متداولة", "منها محسوم", "المادة", "ملاحظة"),
        "items_sub": "كل رصيد مجموع حساباته في ورقة «الحسابات»، والمعاملة أكدها المستخدم", "account_head": ("البند", "رقم الحساب", "اسم الحساب", "المبلغ"),
        "accounts_sub": "الأرصدة من ميزان المراجعة في {end}", "adjust_head": ("التعديل", "رقم الحساب", "المبلغ", "الأثر على الربح"), "adjust_sub": "الفرق بين صافي الربح الدفتري وصافي الربح المعدل",
        "add": "يزيد الربح", "less": "ينقص الربح", "none": "لا توجد تعديلات", "total": "الإجمالي",
    },
    "en": {
        "file": "Zakat calculation {end}.xlsx", "calc": "Zakat calculation", "items": "Items", "accounts": "Accounts", "adjust": "Profit adjustments", "rules": "Rules and sources",
        "span": "For the period from {start} to {end}, {days} days", "estimate": "An estimate to date: the financial year has not ended",
        "head": ("Item", "Amount", "Article", "How it is worked out"), "na": "Not applicable",
        "item_head": ("Item", "Section", "Balance in the books", "Treatment", "Part covered", "Added in full", "Added up to what is deducted", "Current liabilities", "Non-current assets", "Of which deducted", "Current assets", "Of which deducted", "Article", "Note"),
        "items_sub": "Each balance adds up its accounts on the “Accounts” sheet, and a user confirmed each treatment", "account_head": ("Item", "Account code", "Account name", "Amount"),
        "accounts_sub": "Balances from the trial balance at {end}", "adjust_head": ("Adjustment", "Account code", "Amount", "Effect on profit"), "adjust_sub": "The difference between book net profit and adjusted net profit",
        "add": "Adds to profit", "less": "Reduces profit", "none": "No adjustments", "total": "Total",
    },
}  # fmt: skip


def zakat_workbook(company, found: dict, lang: str, brand: Brand) -> tuple[str, bytes]:
    b, a, r = CalculationBook(company, found, lang, brand), _T[lang], found["result"]
    span = a["span"].format(**found)
    front = b.sheet(a["calc"], a["calc"], span, (58, 20, 12, 90), wide=True, exact=True)
    items, first = found["items"], {}

    # The accounts, then the rows that add them up
    ws = b.sheet(a["items"], a["items"], a["items_sub"], (52, 24, 20, 26, *(18,) * 8, 10, 50), wide=True, exact=True)
    detail = b.sheet(a["accounts"], a["accounts"], a["accounts_sub"].format(**found), (52, 18, 52, 20), exact=True)
    n = b.head(detail, a["account_head"])
    for i in items:
        first[i["key"]] = n + 1
        for x in i["accounts"]:
            n += 1
            for c, v in enumerate((b.both(i), x["code"], b.both(x, "name_")), 1):
                b.text(detail, n, c, v)
            b.exact(detail, n, 4, D(x["amount"]))
    detail.auto_filter.ref = f"A{first[items[0]['key']] - 1}:D{n}" if items else None

    top = n = b.head(ws, a["item_head"])
    ws.row_dimensions[top].height = 46
    column = {"equity": "F", "long": "G", "current": "H"}
    sums = dict.fromkeys("CFGHIJKL", ZERO)

    def put(letter: str, formula: str, value: Decimal) -> None:
        b.formula(ws, n, ws[f"{letter}1"].column, formula, value)
        sums[letter] += value

    for i in items:
        n += 1
        amount, part = D(i["amount"]), i["part"] and D(i["part"])
        b.text(ws, n, 1, b.both(i))
        b.text(ws, n, 2, b.say(BLOCKS[i["block"]]))
        at = first[i["key"]]
        b.formula(ws, n, 3, f"=SUM('{a['accounts']}'!D{at}:D{at + len(i['accounts']) - 1})", amount)
        b.text(ws, n, 4, b.say(TREATMENTS[i["treatment"]]))
        if part:
            b.exact(ws, n, 5, part)
        covered, rest = (f"=E{n}", f"=C{n}-E{n}") if part else (f"=C{n}", None)
        if i["block"].endswith("_assets"):
            whole, deducted = ("I", "J") if i["block"] == "non_current_assets" else ("K", "L")
            put(whole, f"=C{n}", amount)
            if i["treatment"] == "deduct":
                put(deducted, covered, part or amount)
        elif i["treatment"] == "keep":
            put("K", f"=-C{n}", -amount)
        else:
            put(column[i["treatment"]], covered, part or amount)
            if rest:
                put(column[i["nature"]], rest, amount - part)
        b.text(ws, n, 13, i["article"])
        b.note(ws, n, 14, i["note"], 50)
    b.text(ws, n + 1, 1, a["total"], bold=True)
    for letter in "FGHIJKL":
        b.formula(ws, n + 1, ws[f"{letter}1"].column, f"=SUM({letter}{top + 1}:{letter}{n})" if items else "=0", sums[letter], True)
    total = lambda letter: f"'{a['items']}'!{letter}{n + 1}"

    # Adjustments of the profit
    ws2 = b.sheet(a["adjust"], a["adjust"], a["adjust_sub"], (60, 18, 20, 24), exact=True)
    m = start = b.head(ws2, a["adjust_head"])
    for x in found["adjustments"]:
        m += 1
        b.text(ws2, m, 1, x["label"], wrap=True)
        b.text(ws2, m, 2, x["account"])
        value = D(x["amount"]) * (1 if x["effect"] == "add" else -1)
        b.exact(ws2, m, 3, value)
        b.text(ws2, m, 4, a[x["effect"]])
    if m == start:
        m += 1
        b.text(ws2, m, 1, a["none"])
    b.text(ws2, m + 1, 1, a["total"], bold=True)
    b.formula(ws2, m + 1, 3, f"=SUM(C{start + 1}:C{m})", D(r["adjustments"]), True)

    # The steps
    row = b.head(front, a["head"])
    where: dict[str, str] = {}
    profit_at = next((k for k, i in enumerate(items, top + 1) if i["key"] == "profit"), None)
    minimum = a["na"] if r["minimum"] is None else D(r["minimum"])

    def step(key: str, formula, value, strong=False, last=False) -> None:
        nonlocal row
        row += 1
        title, article, why = STEPS[key]
        b.step(front, row, b.say(title), formula, value, article=article.replace("،", "," if lang == "en" else "،"), why=b.say(why), strong=strong, last=last)
        where[key] = f"B{row}"

    f = lambda text: "=" + text.format(**where, I=total("I"), J=total("J"), K=total("K"), L=total("L"))
    step("equity", f(total("F")), D(r["equity"]))
    step("long", f(total("G")), D(r["long"]))
    step("excluded", f("IF(AND({I}>0,{I}-{J}>0,{long}>0),ROUND(MIN(({I}-{J})*{long}/{I},{I}-{J}),2),0)"), D(r["excluded"]))
    step("current_added", f("IF(AND({K}>0,{L}>0," + total("H") + ">0),ROUND(MIN({L}*" + total("H") + "/{K},{L}),2),0)"), D(r["current_added"]))
    step("current_excess", f("MAX(" + total("H") + "-{K},0)"), D(r["current_excess"]))
    step("deducted", f("{J}+{L}"), D(r["deducted"]))
    step("liabilities", f("MAX(MIN({long}-{excluded}+{current_added}+{current_excess},{deducted}),0)"), D(r["liabilities"]))
    step("book_profit", f"='{a['items']}'!C{profit_at}" if profit_at else "=0", D(r["book_profit"]))
    step("adjustments", f"='{a['adjust']}'!C{m + 1}", D(r["adjustments"]))
    step("adjusted_profit", f("{book_profit}+{adjustments}"), D(r["adjusted_profit"]))
    step("base", f("{equity}+{liabilities}+{adjustments}-{deducted}"), D(r["base"]), True)
    step("undeducted", f("{I}+{K}-{deducted}"), D(r["undeducted"]))
    step("minimum", f('IF(AND({adjusted_profit}>0,{base}<{adjusted_profit}),MIN({undeducted}+{adjustments},{adjusted_profit}),"' + a["na"] + '")'), minimum)
    step("maximum", f("{equity}+{adjustments}"), D(r["maximum"]))
    step("final", f("MAX(MIN(IF(ISNUMBER({minimum}),MAX({base},{minimum}),{base}),{maximum}),0)"), D(r["final"]), True)
    step("share", None, D(found["saudi_share"]))
    step("saudi_base", f("ROUND({final}*{share}/100,2)"), D(r["saudi_base"]))
    step("days", None, D(found["days"]))
    front[where["days"]].number_format = "0"
    step("zakat", f("ROUND({saudi_base}*2.5%*{days}/354,2)"), D(r["zakat"]), True, True)

    extra = [b.say(x) for x in notes(found)] + ([] if found["whole"] else [a["estimate"]])
    for text in extra:
        b.note(front, front.max_row + (2 if text == extra[0] else 1), 1, text, 170, "865000")
        front.merge_cells(start_row=front.max_row, start_column=1, end_row=front.max_row, end_column=4)
    if found["partners"] != "saudi":
        names = "؛ " if lang == "ar" else "; "
        kind = ("سعودي", "غير سعودي") if lang == "ar" else ("Saudi", "not Saudi")
        b.note(front, front.max_row + 1, 1, names.join(f"{p['name']}: {p['share']}% ({kind[0 if p['saudi'] else 1]})" for p in found["partners"]), 60)
    b.explain(a["rules"], a["rules"], [b.say(x) for x in RULES], [(b.say(t), url) for t, url in SOURCES])
    return a["file"].format(**found), b.content()

