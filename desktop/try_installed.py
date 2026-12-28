"""Install the program silently, use it the way a person does, and check it on the way out. Runs on Windows and macOS in CI.

python desktop/try_installed.py FinPlatform-Setup.exe      (or FinPlatform.dmg)
Figures come from backend/tests/workbooks.py and are fictional. Screenshots go to evidence/."""

import io
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from openpyxl import load_workbook
from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from tests.workbooks import trial_balance

EVIDENCE = ROOT / "evidence"
EMAIL, PASSWORD = "me@example.com", "a long test password"
CLOSING = "16,414,743.05"
NET_PROFIT = "577,234.55"


def shot(page, name):
    page.screenshot(path=EVIDENCE / f"{name}.png")


def set_up(page) -> str:
    expect(page.get_by_role("heading", name="أهلًا بك")).to_be_visible(timeout=180_000)
    shot(page, "1-first-run")
    page.get_by_label("الاسم الكامل").fill("محمد")
    page.get_by_label("اسم الشركة", exact=True).fill("شركة النخيل (بيانات تجريبية)")
    page.locator("[name=email]").fill(EMAIL)
    page.locator("[name=password]").fill(PASSWORD)
    page.get_by_role("button", name="ابدأ").click()
    code = page.get_by_test_id("recovery-code").inner_text()
    assert re.fullmatch(r"(\w{5}-){3}\w{5}", code)
    shot(page, "2-recovery-code")
    page.get_by_label("حفظت الرمز").check()
    page.get_by_role("button", name="متابعة").click()
    page.get_by_role("button", name="أرقام 123").click()  # Latin digits, so amounts can be compared
    return code


def import_file(page, kind, name, content):
    page.get_by_role("link", name="الاستيراد", exact=True).click()
    page.get_by_role("button", name="استيراد ملف").first.click()
    page.locator("[name=kind]").select_option(kind)
    page.locator("[name=file]").set_input_files({"name": name, "mimeType": "application/octet-stream", "buffer": content})
    page.get_by_role("button", name="رفع الملف", exact=True).click()
    apply = page.get_by_role("button", name="تطبيق وفحص البيانات")
    expect(apply).to_be_visible(timeout=30_000)
    if kind == "trial_balance":
        period = page.locator("label", has_text="الميزان كما في نهاية").locator("select")
        period.select_option(index=12)
        page.locator("label", has_text="الحركة في الملف تغطي").locator("select").select_option("ytd")
    apply.click()
    if kind == "chart_of_accounts":
        link(page)
        shot(page, "3-lines")
    if kind == "trial_balance":
        page.get_by_role("button", name=re.compile("استبعاد 6")).click()
        page.locator("[name=reason]").fill("إجماليات مكررة")
        page.get_by_role("dialog").get_by_role("button", name=re.compile("استبعاد|حفظ")).click()
        expect(page.get_by_role("dialog")).to_have_count(0)
        shot(page, "4-review")
    page.get_by_role("button", name="إرسال للاعتماد").click()
    page.get_by_role("button", name="اعتماد وترحيل").click()
    expect(page.get_by_text("مُرحّل").first).to_be_visible(timeout=30_000)


def template(page, kind) -> set:
    """The first column pair of the Excel template, fetched the way its link does."""
    data = page.evaluate(
        """async (kind) => {
            const me = await (await fetch('/api/auth/me')).json()
            const r = await fetch(`/api/companies/${me.companies[0].id}/imports/templates/${kind}`)
            return [...new Uint8Array(await r.arrayBuffer())]
        }""",
        kind,
    )
    rows = load_workbook(io.BytesIO(bytes(data))).worksheets[0].iter_rows(max_col=2, values_only=True)
    return {c for r in rows for c in r}


def work(page):
    page.get_by_role("link", name="السنوات والفترات").click()
    page.get_by_role("button", name="إضافة سنة").first.click()
    page.locator("[name=name]").fill("2025")
    page.locator("[name=start_date]").fill("2025-01-01")
    page.get_by_role("button", name="حفظ").click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    assert "الأصول المتداولة" in template(page, "chart_of_accounts")
    # The same chart in the old binary format
    import_file(page, "chart_of_accounts", "شجرة الحسابات.xls", (ROOT / "backend/tests/files/chart.xls").read_bytes())
    assert "1101" in template(page, "trial_balance")
    import_file(page, "trial_balance", "ميزان المراجعة.xlsx", trial_balance(hierarchy=True))
    check_books(page)
    shot(page, "5-trial-balance")
    statements(page)
    analysis(page)


# What a person chooses where the program does not guess. The accounts are those of the fictional trial balance.
LINES = {
    "1101": "cash", "1102": "cash", "1201": "receivables_gross", "1202": "receivables_allowance", "1301": "inventory_cost",
    "1401": "prepayments", "1501": "ppe_cost", "1502": "ppe_depreciation", "2101": "trade_payables", "2201": "loans_non_current",
    "4101": "revenue_gross", "4102": "revenue_deductions", "5101": "cost_of_sales_direct", "5201": "admin_expenses",
    "5202": "admin_expenses", "5203": "admin_depreciation", "5204": "admin_expenses", "5301": "finance_cost_paid",
}  # fmt: skip


def link(page):
    """Choose the line of every account in the chart being imported: what is clear in one click, the rest one by one."""
    page.get_by_role("button", name=re.compile("تأكيد الاقتراحات الواضحة")).click()
    done = page.get_by_text("كل الحسابات مرتبطة")
    unclear = page.locator("main div", has=page.get_by_role("heading", name=re.compile("حسابات تحتاج إلى نظرك"))).last
    page.wait_for_timeout(1000)
    if not done.count():
        for code, line in LINES.items():
            choice = page.locator(f'main > section select[aria-label^="{code} "]:visible')
            if choice.count():
                choice.first.select_option(line)
        unclear.get_by_role("button", name=re.compile(r"^تأكيد \(")).click()
    expect(done).to_be_visible(timeout=30_000)


def statements(page):
    """Nothing is left to link after the chart was approved: read the statements and their Excel file."""
    page.get_by_role("link", name="القوائم المالية", exact=True).first.click()
    total = page.get_by_role("row", name=re.compile("إجمالي الأصول [0-9]")).inner_text().split()[-2:]
    claims = page.get_by_role("row", name=re.compile("إجمالي حقوق الملكية والالتزامات")).inner_text().split()[-2:]
    assert total == claims, (total, claims)
    shot(page, "7-financial-position")
    page.get_by_role("button", name="الربح أو الخسارة").click()
    page.get_by_role("button", name="إظهار الهللات").click()
    expect(page.get_by_text(NET_PROFIT).last).to_be_visible()
    shot(page, "8-profit-or-loss")
    answers(page)
    data = page.evaluate(
        "async (url) => [...new Uint8Array(await (await fetch(url)).arrayBuffer())]",
        page.get_by_role("link", name="تنزيل Excel").get_attribute("href"),
    )
    book = load_workbook(io.BytesIO(bytes(data)), data_only=True)
    first = [r[:4] for r in book.worksheets[0].iter_rows(values_only=True)]
    checks = [r[3] for r in first if r[3] in ("مطابق", "غير مطابق")]
    assert len(checks) == 9 and set(checks) == {"مطابق"}, first
    assert {"ميزان المراجعة", "المركز المالي", "التدفقات النقدية", "إيضاحات المركز المالي"} <= set(book.sheetnames)


def answers(page):
    """Assets bought on credit, a loan received and the part due within a year. Made-up: 215,000 bought, 50,000 still owed."""
    page.get_by_role("button", name="التدفقات النقدية", exact=True).click()
    end = page.get_by_role("row", name=re.compile("النقد في نهاية الفترة")).inner_text()
    page.get_by_role("button", name="الأصول والقروض والإيجارات").click()
    for name, value in (
        ("asset_payables-2024-12-31", "0"), ("asset_payables-2025-12-31", "50,000"), ("loans_received-2025-12-31", "200000"),
        ("loans_due-2025-12-31", "300000"),
    ):  # fmt: skip
        page.locator(f"[name='{name}']").first.fill(value)
    page.locator("[name=reason]").fill("أرقام افتراضية للتجربة")
    shot(page, "8b-answers")
    page.get_by_role("dialog").get_by_role("button", name="حفظ").click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    expect(page.get_by_role("row", name=re.compile("شراء ممتلكات.*165,000"))).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("سداد قروض.*500,000"))).to_be_visible()
    assert page.get_by_role("row", name=re.compile("النقد في نهاية الفترة")).inner_text() == end
    shot(page, "8c-cash-flows")


def clear(page, company: bool) -> str:
    """Start over, after a wrong password is refused. Returns where the backup is."""
    page.get_by_role("link", name="الإدارة", exact=True).click()
    page.get_by_role("button", name="مسح البيانات" if company else "مسح كل شيء").click()
    dialog = page.get_by_role("dialog")
    dialog.locator("[name=password]").fill("not the password")
    dialog.get_by_role("button", name="احفظ نسخة ثم امسح").click()
    expect(dialog.get_by_text("كلمة المرور الحالية غير صحيحة")).to_be_visible()
    dialog.locator("[name=password]").fill(PASSWORD)
    shot(page, "11-clear-company" if company else "12-clear-all")
    dialog.get_by_role("button", name="احفظ نسخة ثم امسح").click()
    backup = dialog.locator(".font-mono").inner_text(timeout=60_000)
    dialog.get_by_role("button", name="متابعة").click()
    if company:
        page.get_by_role("link", name="حالة البيانات").click()
        expect(page.get_by_text("لم يُعتمد أي ميزان مراجعة بعد")).to_be_visible()
    else:
        expect(page.get_by_role("heading", name="أهلًا بك")).to_be_visible(timeout=30_000)
    return backup


def analysis(page):
    """The dashboard and the ratios of the same figures. 661,234.55 of operating profit over 84,000 of finance costs is 7.87."""
    page.get_by_role("link", name="لوحة المؤشرات").click()
    expect(page.get_by_text("ما الذي غيّر صافي الربح؟")).to_be_visible(timeout=30_000)
    shot(page, "9-dashboard")
    page.get_by_role("button", name=re.compile("صافي الربح")).first.click()
    expect(page.get_by_role("dialog").get_by_text(f"({NET_PROFIT})")).to_be_visible(timeout=30_000)
    page.get_by_role("button", name="إغلاق").click()
    page.get_by_role("link", name="التحليل المالي").first.click()
    expect(page.locator("summary", has_text="تغطية تكاليف التمويل").get_by_text("7.87 مرة", exact=True)).to_be_visible(timeout=30_000)
    shot(page, "10-analysis")
    data = page.evaluate(
        "async (url) => [...new Uint8Array(await (await fetch(url)).arrayBuffer())]",
        page.get_by_role("link", name="تنزيل Excel").get_attribute("href"),
    )
    assert "النسب المالية" in load_workbook(io.BytesIO(bytes(data))).sheetnames


def identity(page):
    """A made-up logo: green with some red. The program and its files take these colours."""
    im = Image.new("RGB", (900, 400), "white")
    draw = ImageDraw.Draw(im)
    draw.ellipse((60, 60, 340, 340), fill="#1c8a3c")
    draw.rectangle((420, 150, 840, 250), fill="#a01c1c")
    out = io.BytesIO()
    im.save(out, "PNG")
    page.get_by_role("link", name="هوية الشركة").click()
    page.locator("[name=logo]").set_input_files({"name": "شعار.png", "mimeType": "image/png", "buffer": out.getvalue()})
    expect(page.get_by_role("button", name="تغيير الشعار")).to_be_visible(timeout=30_000)
    # The green of the logo, a little darker so that white text on it can be read
    expect(page.locator("html")).to_have_attribute("style", re.compile("--color-palm: #1[a-c]8"), timeout=30_000)
    shot(page, "13-identity")


def files(page, save):
    """The statements as PDF, the dashboard as PDF and as a page. `save(click, name)` presses, and returns what the browser downloaded."""
    from pypdf import PdfReader

    page.get_by_role("link", name="القوائم المالية", exact=True).first.click()
    made = save(lambda: page.get_by_role("button", name="تنزيل PDF").click(), "القوائم.pdf")
    pages = PdfReader(made).pages
    assert pages[0].mediabox.height > pages[0].mediabox.width, "not a sheet of paper"
    assert len(pages) == 5 and NET_PROFIT in "".join(p.extract_text() for p in pages), len(pages)
    page.get_by_role("link", name="لوحة المؤشرات").click()
    made = save(lambda: page.get_by_role("button", name="تنزيل PDF").click(), "لوحة.pdf")
    assert PdfReader(made).pages[0].mediabox.width > PdfReader(made).pages[0].mediabox.height
    text = save(lambda: page.get_by_role("button", name="تنزيل HTML").click(), "لوحة.html").read_text("utf-8")
    assert "7.87" in text and "data-tab" in text and "data:font/woff2" in text and "data:image/png" in text
    assert not re.search(r"""(src|href)=["']?(http|/)|url\(["']?(http|/)""", text), "the page needs something outside it"


def decisions(page, save):
    """The dashboard's order, statements approved and reopened, and the zakat with its report."""
    from pypdf import PdfReader

    page.get_by_role("link", name="لوحة المؤشرات").click()
    order = lambda: page.locator("[data-card]").evaluate_all("cards => cards.map((c) => c.dataset.card)")
    expect(page.locator("[data-card=ratios]")).to_be_visible(timeout=30_000)
    before = order()
    page.get_by_role("button", name="ترتيب البطاقات").click()
    page.get_by_role("button", name=re.compile("^تأخير: الإيرادات")).click()
    page.get_by_role("button", name="تم", exact=True).click()
    expect(page.get_by_role("button", name="ترتيب البطاقات")).to_be_visible(timeout=30_000)
    page.reload()
    expect(page.locator("[data-card=ratios]")).to_be_visible(timeout=30_000)
    assert order()[:2] == [before[1], before[0]], order()

    page.get_by_role("link", name="القوائم المالية", exact=True).first.click()
    page.get_by_role("button", name="اعتماد القوائم").click()
    dialog = page.get_by_role("dialog")
    dialog.locator("[name=accept]").check()
    dialog.get_by_role("button", name="اعتماد القوائم").click()
    expect(page.get_by_text(re.compile("اعتمدها محمد")).first).to_be_visible(timeout=30_000)
    shot(page, "13b-approved")
    page.get_by_role("button", name="إلغاء اعتماد القوائم").click()
    dialog.locator("[name=reason]").fill("تجربة")
    dialog.get_by_role("button", name="إلغاء اعتماد القوائم").click()
    expect(page.get_by_role("button", name="اعتماد القوائم", exact=True)).to_be_visible(timeout=30_000)

    page.get_by_role("link", name="حساب الزكاة").click()
    page.get_by_role("button", name=re.compile("تأكيد الاقتراحات")).click()
    page.get_by_role("button", name="لا توجد تعديلات").click()
    page.get_by_role("button", name="كل الشركاء سعوديون").click()
    expect(page.get_by_text("97,917.84").first).to_be_visible(timeout=30_000)  # 3,798,675.55 at 2.5%, for 365 days of 354
    shot(page, "13c-zakat")
    made = save(lambda: page.get_by_role("button", name="تنزيل PDF").click(), "الزكاة.pdf")
    assert "97,917.84" in "".join(p.extract_text() for p in PdfReader(made).pages)


def sign_in(page):
    page.locator("[name=email]").fill(EMAIL)
    page.locator("[name=password]").fill(PASSWORD)
    page.locator("[name=password]").press("Enter")
    expect(page.get_by_role("link", name="حالة البيانات")).to_be_visible(timeout=30_000)


def save_backup(page, save) -> Path:
    page.get_by_role("link", name="الإدارة", exact=True).click()
    made = save(lambda: page.get_by_role("button", name="حفظ نسخة احتياطية").click(), "نسختي.dump")
    expect(page.get_by_text("نزلت النسخة")).to_be_visible(timeout=60_000)
    return made


def bring_back(page, file: Path | None):
    """From a chosen file on the first-run screen, or from the program's own list in the administration page."""
    if file:
        page.get_by_role("button", name="عندي نسخة احتياطية").click()
    else:
        page.get_by_role("link", name="الإدارة", exact=True).click()
        page.get_by_role("button", name="استرجاع نسخة").click()
    dialog = page.get_by_role("dialog")
    if file:
        dialog.locator("[name=file]").set_input_files(file)
    else:
        dialog.get_by_text("قبل المسح").last.click()  # the oldest one, made before the company was cleared
        dialog.locator("[name=password]").fill(PASSWORD)
    shot(page, "14-restore-file" if file else "15-restore-list")
    dialog.get_by_role("button", name="استرجاع", exact=True).click()
    expect(page.get_by_role("dialog").get_by_text(EMAIL)).to_be_visible(timeout=120_000)
    page.get_by_role("button", name="متابعة").click()
    sign_in(page)
    check_books(page)


def check_books(page):
    page.get_by_role("link", name="حالة البيانات").click()
    expect(page.get_by_text(CLOSING).first).to_be_visible(timeout=30_000)


# ---- what differs between the two systems

WINDOWS = sys.platform == "win32"
if WINDOWS:
    APP = Path(os.environ["ProgramFiles"]) / "FinPlatform" / "FinPlatform.exe"
    PG_RESTORE = APP.parent / "pgsql/bin/pg_restore.exe"
    HOME = Path("C:/Users/محمد تجربة")
else:
    BUNDLE = Path("/Applications/FinPlatform.app")
    APP = BUNDLE / "Contents/MacOS/FinPlatform"
    PG_RESTORE = BUNDLE / "Contents/Resources/pgsql/bin/pg_restore"
    HOME = Path("/tmp/محمد تجربة")


def out(*args) -> str:
    return subprocess.run(list(map(str, args)), capture_output=True, check=False).stdout.decode("utf-8", "replace")


def running(name: str) -> list[int]:
    if WINDOWS:
        return [int(m) for m in re.findall(r'^"[^"]*","(\d+)"', out("tasklist", "/fi", f"imagename eq {name}.exe", "/fo", "csv", "/nh"), re.MULTILINE)]
    return [int(x) for x in out("pgrep", "-x", name).split()]


def own_postgres() -> bool:
    if WINDOWS:
        return "FinPlatform" in out("powershell", "-NoProfile", "-Command", "(Get-Process postgres -ErrorAction SilentlyContinue).Path")
    return bool(out("pgrep", "-f", f"{BUNDLE}/Contents/Resources/pgsql/bin/postgres"))


def books() -> Path:
    if WINDOWS:
        return next((Path(os.environ["ProgramData"]) / "FinPlatform").iterdir())
    return Path.home() / "Library/Application Support/FinPlatform"


def install(setup: str):
    if WINDOWS:
        subprocess.run([setup, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=True, timeout=600)
    else:
        disk = Path("/tmp/finplatform-disk")
        subprocess.run(["hdiutil", "attach", setup, "-nobrowse", "-mountpoint", disk], check=True, stdout=subprocess.DEVNULL)
        shutil.rmtree(BUNDLE, ignore_errors=True)
        subprocess.run(["ditto", disk / BUNDLE.name, BUNDLE], check=True)
        subprocess.run(["hdiutil", "detach", disk], check=True, stdout=subprocess.DEVNULL)
    assert APP.exists()


def private(folder: Path):
    """Only this computer reaches the program, and only this account reads the books."""
    if WINDOWS:
        listening = out(
            "powershell", "-NoProfile", "-Command",
            "Get-NetTCPConnection -State Listen | Where-Object { (Get-Process -Id $_.OwningProcess).Path "
            "-like '*FinPlatform*' } | ForEach-Object LocalAddress",
        ).split()  # fmt: skip
        access = out("icacls", folder)
        assert "Everyone" not in access and "BUILTIN\\Users" not in access, access
    else:
        ours = ",".join(map(str, running("FinPlatform") + running("postgres")))
        listening = [x.rsplit(":", 1)[0] for x in re.findall(r"TCP (\S+) \(LISTEN\)", out("lsof", "-nP", "-a", "-p", ours, "-iTCP", "-sTCP:LISTEN"))]
        assert folder.stat().st_mode & 0o077 == 0
    assert len(listening) >= 2 and set(listening) == {"127.0.0.1"}, listening


# ---- the same on both


def until(what, test, seconds=60):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return
        time.sleep(0.25)
    raise AssertionError(f"timed out: {what}")


def ended():
    until("the program and its database stopped", lambda: not running("FinPlatform") and not own_postgres())


def begin(page):
    """Open the program from its icon and go to the page it opens."""
    env = dict(os.environ)
    if WINDOWS:  # an Arabic account name puts every profile path outside ASCII
        for name in ("USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP"):
            (HOME / name).mkdir(parents=True, exist_ok=True)
            env[name] = str(HOME / name)
    address = lambda: (books() / "address.txt") if books_exist() else None
    if left := address():  # by a crash; the program clears it too, but later than this looks
        left.unlink(missing_ok=True)
    started = time.monotonic()
    if WINDOWS:
        subprocess.Popen([APP], env=env)
    else:
        subprocess.run(["open", BUNDLE], check=True)
    until("the address", lambda: (a := address()) and a.exists() and a.read_text(), 90)
    page.goto(address().read_text())
    shot(page, "0-first-moment")
    expect(page.locator("#root > *").first).to_be_visible(timeout=180_000)  # the waiting page turns into the program by itself
    print(f"ready in {time.monotonic() - started:.1f} s")


def books_exist() -> bool:
    try:
        return books().exists()
    except (OSError, StopIteration):
        return False


def quit_(page):
    page.get_by_role("button", name="إغلاق البرنامج").click()
    expect(page.get_by_text("أُغلق البرنامج")).to_be_visible()
    ended()


def crash():
    for pid in running("FinPlatform"):
        if WINDOWS:
            subprocess.run(["taskkill", "/f", "/pid", str(pid)], check=True)
        else:
            os.kill(pid, signal.SIGKILL)
    until("it is gone", lambda: not running("FinPlatform"))


def downloads(page, folder: Path):
    folder.mkdir(parents=True, exist_ok=True)

    def save(click, name: str) -> Path:
        with page.expect_download(timeout=90_000) as d:
            click()
        print("downloaded", d.value.suggested_filename)
        d.value.save_as(folder / name)
        shutil.copy(folder / name, EVIDENCE)
        return folder / name

    return save


def use(setup: str, page):
    begin(page)
    until("the computer's own browser opened", lambda: any(map(running, ("msedge", "chrome", "Safari", "Google Chrome"))), 30)
    code = set_up(page)
    work(page)
    folder = books()
    private(folder)
    second = subprocess.run([APP], check=False, timeout=60)
    assert second.returncode == 0 and len(running("FinPlatform")) == 1, (second, running("FinPlatform"))
    print("PASS first run in the browser, import, approval, local only, a second opening joins the first")

    crash()
    begin(page)
    check_books(page)  # still signed in, nothing lost
    restore(folder, next((folder / "backups").glob("[0-9]*.dump")))
    print("PASS books survive a crash; the daily backup restores")

    if WINDOWS:
        install(setup)  # over the running program, which the installer closes
        ended()
    else:
        quit_(page)
        install(setup)
    begin(page)
    check_books(page)
    page.get_by_role("button", name="تسجيل الخروج").click()
    page.get_by_role("button", name="نسيت كلمة المرور").click()
    page.locator("[name=email]").fill(EMAIL)
    page.locator("[name=code]").fill(code)
    page.locator("[name=new]").fill(PASSWORD)
    page.get_by_role("button", name="تغيير كلمة المرور والدخول").click()
    assert page.get_by_test_id("recovery-code").inner_text() != code
    page.get_by_label("حفظت الرمز").check()
    page.get_by_role("button", name="متابعة").click()
    check_books(page)
    print("PASS update keeps the books; password recovery")

    save = downloads(page, HOME / "ملفاتي")
    identity(page)
    mine = save_backup(page, save)
    assert not list((folder / "backups").glob("saving-*"))
    files(page, save)
    print("PASS logo and colours; backup, statements and dashboard as downloads")
    decisions(page, save)
    print("PASS the dashboard's order, approval of the statements and its undoing, zakat and its report")
    restore(folder, mine)

    backup = Path(clear(page, company=True))
    assert backup.parent == folder / "backups", backup
    restore(folder, backup, live=False)
    assert Path(clear(page, company=False)).exists() and backup.exists()
    print("PASS one company and then everything cleared, each after a backup that restores")
    bring_back(page, mine)
    assert page.locator("aside img").get_attribute("src").startswith("data:image/png")
    page.get_by_role("link", name="الإدارة", exact=True).click()
    clear(page, company=True)
    bring_back(page, None)
    assert list((folder / "backups").glob("before-restore-*.dump"))
    shot(page, "16-last")
    quit_(page)
    shot(page, "17-closed")
    print("PASS a saved backup on a first run, and the program's own copy, both brought back; closed from the page")

    begin(page)
    if WINDOWS:  # removing it also closes it
        subprocess.run([APP.parent / "unins000.exe", "/VERYSILENT", "/SUPPRESSMSGBOXES"], check=True)
        until("program removed", lambda: not APP.exists())
    else:  # the way the Dock's Quit and a shutdown ask
        subprocess.run(["osascript", "-e", 'tell application id "sa.finplatform.desktop" to quit'], check=True, timeout=60)
    ended()
    assert (folder / "database" / "PG_VERSION").exists(), "the books are gone"
    print("PASS closed by the system in order; the books stay")


def main(setup: str):
    EVIDENCE.mkdir(exist_ok=True)
    try:
        install(setup)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge") if WINDOWS else pw.webkit.launch()  # webkit is Safari's engine
            page = browser.new_page(viewport={"width": 1280, "height": 820}, accept_downloads=True)
            try:
                use(setup, page)
            except BaseException:
                shot(page, "failure-page")
                raise
            finally:
                browser.close()
    except BaseException:
        for log in (books() / "logs").glob("*") if books_exist() else ():
            print(f"---- {log.name}", log.read_text("utf-8", "replace")[-6000:], sep="\n")
        raise
    finally:
        if books_exist():
            shutil.copytree(books() / "logs", EVIDENCE / "logs", dirs_exist_ok=True)


def restore(folder: Path, dump: Path, live: bool = True):
    """Bring a backup back into an empty database. `live`: the books have not changed since, so the figures agree."""
    import psycopg

    key = (folder / "database.key").read_text()
    dump = shutil.copy(dump, folder / "restore-test.dump")  # PostgreSQL's tools cannot read a path with Arabic in it
    port = (folder / "database" / "postmaster.pid").read_text().splitlines()[3]
    where = f"host=127.0.0.1 port={port} user=fin password={key} dbname="
    with psycopg.connect(where + "postgres", autocommit=True) as c:
        c.execute("CREATE DATABASE restored")
        subprocess.run(
            [PG_RESTORE, "-h", "127.0.0.1", "-p", port, "-U", "fin", "-d", "restored",
             "--exit-on-error", dump], env=os.environ | {"PGPASSWORD": key}, check=True,
        )  # fmt: skip
        lines = "SELECT count(*), sum(closing_debit), sum(closing_credit) FROM trial_balance_lines"
        with psycopg.connect(where + "restored") as r, psycopg.connect(where + "fin") as now:
            got, want = r.execute(lines).fetchone(), now.execute(lines).fetchone()
        assert got[0] == 22 and (got == want if live else want[0] == 0), (got, want)
        c.execute("DROP DATABASE restored")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    main(sys.argv[1])
