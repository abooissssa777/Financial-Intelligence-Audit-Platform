"""Realistic accounting files. The company and every figure are fictional, for tests and demo only."""

import io
from decimal import Decimal

from openpyxl import Workbook

# code, name, type, opening net, movement debit, movement credit (debit-positive)
ACCOUNTS = [
    ("1101", "النقد بالصندوق", "asset", "45250.00", "318400.50", "322150.25"),
    ("1102", "بنك الراجحي - جاري", "asset", "1284310.75", "9412875.40", "8967420.15"),
    ("1201", "ذمم مدينة - عملاء", "asset", "2145880.00", "7935000.00", "7612450.60"),
    ("1202", "مخصص خسائر ائتمانية متوقعة", "asset", "-96500.00", "0", "28400.00"),
    ("1301", "مخزون بضاعة", "asset", "1876430.20", "4980115.00", "5104220.35"),
    ("1401", "ضريبة القيمة المضافة - مدخلات", "asset", "112340.10", "747017.25", "738200.00"),
    ("1501", "مباني ومعدات - تكلفة", "asset", "3450000.00", "215000.00", "0"),
    ("1502", "مجمع الاستهلاك", "asset", "-1120000.00", "0", "345000.00"),
    ("2101", "ذمم دائنة - موردون", "liability", "-1698420.05", "5610300.00", "5727132.25"),
    ("2102", "ضريبة القيمة المضافة - مخرجات", "liability", "-176250.00", "1012000.00", "1035000.00"),
    ("2201", "قرض طويل الأجل", "liability", "-1200000.00", "300000.00", "0"),
    ("2301", "مخصص نهاية الخدمة", "liability", "-389041.00", "24000.00", "97500.00"),
    ("3101", "رأس المال", "equity", "-3000000.00", "0", "0"),
    ("3201", "أرباح مبقاة", "equity", "-1234000.00", "0", "0"),
    ("4101", "إيرادات المبيعات", "income", "0", "0", "6900000.00"),
    ("4102", "مردودات ومسموحات المبيعات", "income", "0", "84500.00", "0"),
    ("5101", "تكلفة المبيعات", "expense", "0", "5104220.35", "0"),
    ("5201", "رواتب وأجور", "expense", "0", "742000.00", "0"),
    ("5202", "إيجارات", "expense", "0", "180000.00", "0"),
    ("5203", "مصروف استهلاك", "expense", "0", "345000.00", "0"),
    ("5204", "مصروفات عمومية وإدارية", "expense", "0", "96844.85", "0"),
    ("5301", "تكاليف تمويل", "expense", "0", "0", "0"),
]
GROUPS = {"1": "الأصول", "2": "الالتزامات", "3": "حقوق الملكية", "4": "الإيرادات", "5": "المصروفات"}
D = Decimal


def rows():
    """Opening, movement and closing for each account. Finance cost is the balancing movement."""
    out = []
    gap = sum(D(d) - D(c) for *_, d, c in ACCOUNTS)
    assert sum(D(a[3]) for a in ACCOUNTS) == 0
    for code, name, kind, opening, debit, credit in ACCOUNTS:
        o, d, c = D(opening), D(debit), D(credit)
        if code == "5301":
            d, c = (max(-gap, D(0)), max(gap, D(0)))
        n = o + d - c
        out.append((code, name, kind, max(o, D(0)), max(-o, D(0)), d, c, max(n, D(0)), max(-n, D(0))))
    return out


def trial_balance(*, hierarchy=False, change=None, total=True) -> bytes:
    """Title rows, a merged two-row Arabic header, and a total row, as local ERPs export it."""
    wb = Workbook()
    ws = wb.active
    ws.title = "ميزان المراجعة"
    ws.append(["شركة النخيل التجارية (بيانات تجريبية)"])
    ws.append(["ميزان المراجعة من 01/01/2025 إلى 31/12/2025"])
    ws.append([])
    ws.append(["رقم الحساب", "اسم الحساب", "الرصيد الافتتاحي", None, "الحركة", None, "الرصيد الختامي", None])
    ws.append([None, None, "مدين", "دائن", "مدين", "دائن", "مدين", "دائن"])
    for area in ("A4:A5", "B4:B5", "C4:D4", "E4:F4", "G4:H4"):
        ws.merge_cells(area)
    data = rows()
    body = []
    for g, name in GROUPS.items():
        members = [r for r in data if r[0].startswith(g)]
        if hierarchy:
            sums = [sum(r[i] for r in members) for i in range(3, 9)]
            o, n = sums[0] - sums[1], sums[4] - sums[5]
            body.append(
                [int(g), name, max(o, D(0)), max(-o, D(0)), sums[2], sums[3], max(n, D(0)), max(-n, D(0))]
            )
        body += [[int(r[0]), r[1], *r[3:]] for r in members]
    for r in body:
        ws.append([float(x) if isinstance(x, Decimal) else x for x in r])
    if total:
        ws.append([None, "الإجمالي", *(float(sum(r[i] for r in data)) for i in range(3, 9))])
    for ref, value in (change or {}).items():
        ws[ref] = value
    return save(wb)


def chart(*, change=None, extra=()) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(["رقم الحساب", "اسم الحساب", "نوع الحساب", "الحساب الأب"])
    terms = {"asset": "أصول", "liability": "التزامات", "equity": "حقوق الملكية", "income": "إيرادات", "expense": "مصروفات"}
    kinds = dict(zip(GROUPS, terms, strict=True))
    for g, name in GROUPS.items():
        ws.append([g, name, terms[kinds[g]], None])
    for code, name, kind, *_ in ACCOUNTS:
        ws.append([code, name, terms[kind], code[0]])
    for r in extra:
        ws.append(r)
    for ref, value in (change or {}).items():
        ws[ref] = value
    return save(wb)


def save(wb: Workbook) -> bytes:
    f = io.BytesIO()
    wb.save(f)
    return f.getvalue()
