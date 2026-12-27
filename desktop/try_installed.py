"""Install the program silently, use it the way a person does, and check it on the way out. Runs on Windows in CI.

python desktop/try_installed.py FinPlatform-Setup.exe
Figures come from backend/tests/workbooks.py and are fictional. Screenshots go to evidence/."""

import ctypes
import io
import os
import re
import shutil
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
    """The statements as PDF, the dashboard as PDF and as a page. `save(click, name)` presses, answers "save as" and returns the file."""
    from pypdf import PdfReader

    page.get_by_role("link", name="القوائم المالية", exact=True).first.click()
    made = save(lambda: page.get_by_role("button", name="تنزيل PDF").click(), "القوائم.pdf")
    pages = PdfReader(made).pages
    assert len(pages) == 5 and NET_PROFIT in "".join(p.extract_text() for p in pages), len(pages)
    page.get_by_role("link", name="لوحة المؤشرات").click()
    made = save(lambda: page.get_by_role("button", name="تنزيل PDF").click(), "لوحة.pdf")
    assert PdfReader(made).pages[0].mediabox.width > PdfReader(made).pages[0].mediabox.height
    text = save(lambda: page.get_by_role("button", name="تنزيل HTML").click(), "لوحة.html").read_text("utf-8")
    assert "7.87" in text and "data-tab" in text and "data:font/woff2" in text and "data:image/png" in text
    assert not re.search(r"""(src|href)=["']?(http|/)|url\(["']?(http|/)""", text), "the page needs something outside it"


def sign_in(page):
    page.locator("[name=email]").fill(EMAIL)
    page.locator("[name=password]").fill(PASSWORD)
    page.locator("[name=password]").press("Enter")
    expect(page.get_by_role("link", name="حالة البيانات")).to_be_visible(timeout=30_000)


def save_backup(page, save) -> Path:
    page.get_by_role("link", name="الإدارة", exact=True).click()
    made = save(lambda: page.get_by_role("button", name="حفظ نسخة احتياطية").click(), "نسختي.dump")
    expect(page.get_by_text("حُفظت النسخة هنا")).to_be_visible(timeout=60_000)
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


# ---- Windows only from here ----

APP = Path(os.environ.get("ProgramFiles", "")) / "FinPlatform" / "FinPlatform.exe"


def running(image: str) -> list[int]:
    out = subprocess.run(["tasklist", "/fi", f"imagename eq {image}", "/fo", "csv", "/nh"], capture_output=True).stdout
    return [int(m) for m in re.findall(rb'^"[^"]*","(\d+)"', out, re.M)]


def until(what, test, seconds=60):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return
        time.sleep(0.25)
    raise AssertionError(f"timed out: {what}")


def answer_save_dialog(target: Path):
    """Type a path into Windows' own "save as" window and accept it, as a person would."""
    user32 = ctypes.windll.user32
    user32.SendMessageW.argtypes = user32.PostMessageW.argtypes = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p)
    for f in (user32.GetDlgCtrlID, user32.IsWindowVisible, user32.IsWindow):
        f.argtypes = (ctypes.c_void_p,)
    ours = set(running("FinPlatform.exe"))
    callback = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def name(handle) -> str:
        text = ctypes.create_unicode_buffer(100)
        user32.GetClassNameW(ctypes.c_void_p(handle), text, 100)
        return text.value

    def text(handle) -> str:
        out = ctypes.create_unicode_buffer(500)
        user32.SendMessageW(handle, 0x000D, 500, ctypes.cast(out, ctypes.c_void_p))  # WM_GETTEXT
        return out.value

    def each(list_windows) -> list[int]:
        found = []
        list_windows(callback(lambda handle, _: found.append(handle) or True))
        return found

    def parts(top) -> list[int]:
        return each(lambda c: user32.EnumChildWindows(ctypes.c_void_p(top), c, None))

    def dialogs() -> list[int]:
        found = []
        for top in each(lambda c: user32.EnumWindows(c, None)):
            owner = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(ctypes.c_void_p(top), ctypes.byref(owner))
            if owner.value in ours and name(top) == "#32770" and user32.IsWindowVisible(top):
                found.append(top)
        return found

    def pick(top, kind: str, number: int) -> int | None:
        found = [h for h in parts(top) if name(h) == kind]
        return next((h for h in found if user32.GetDlgCtrlID(h) == number), None)

    def ready() -> bool:
        return any(pick(top, "Edit", 1001) and pick(top, "Button", 1) for top in dialogs())

    def describe():
        for top in dialogs():
            print("window", repr(text(top)))
            for h in parts(top):
                if user32.IsWindowVisible(h):
                    print("  ", name(h), user32.GetDlgCtrlID(h), repr(text(h)))

    def answered() -> bool:
        """Fill in the name and press Save, again if the window was not ready to take it. True once the window has gone."""
        for top in dialogs():
            field, button = pick(top, "Edit", 1001), pick(top, "Button", 1)
            if field and button:
                # Typed letter by letter: the window keeps its own suggestion when the text is merely replaced
                user32.SendMessageW(field, 0x00B1, 0, -1)  # EM_SETSEL, everything
                for letter in str(target):
                    user32.SendMessageW(field, 0x0102, ord(letter), 1)  # WM_CHAR
                time.sleep(1)
                typed = text(field)
                print("save window:", typed)
                if typed == str(target):
                    user32.PostMessageW(button, 0x00F5, None, None)  # BM_CLICK
        time.sleep(2)
        return not dialogs()

    try:
        until("the save window", ready, 60)
        time.sleep(1)  # it is still filling in its own suggestion
        until("the save window closed", answered, 30)
    except AssertionError:
        describe()
        raise


def native_save(folder: Path):
    folder.mkdir(parents=True, exist_ok=True)

    def save(click, name: str) -> Path:
        target = folder / name
        target.unlink(missing_ok=True)
        started = time.time()
        click()
        answer_save_dialog(target)
        try:
            until(f"{name} saved", lambda: target.exists() and target.stat().st_size > 1000, 60)
        except AssertionError:
            for root in (folder.parent, Path.home() / "Downloads"):
                print("new files:", [str(p) for p in root.rglob("*") if p.is_file() and p.stat().st_mtime > started][:40])
            raise
        time.sleep(1)
        shutil.copy(target, EVIDENCE)
        return target

    return save


class Window:
    """The program's own window, driven through WebView2's debugging port."""

    def __init__(self, pw, home: Path):
        # An Arabic account name puts every profile path outside ASCII
        env = os.environ | {"FIN_TEST_WINDOW_PORT": "9333"}
        for name in ("USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP"):
            (home / name).mkdir(parents=True, exist_ok=True)
            env[name] = str(home / name)
        for name in ("Desktop", "Documents", "Downloads"):  # every real account has them, and the save window opens there
            (home / "USERPROFILE" / name).mkdir(exist_ok=True)
        self.started = time.monotonic()
        self.process = subprocess.Popen([APP], env=env)
        self.browser = self.error = None

        def connect():
            try:
                self.browser = pw.chromium.connect_over_cdp("http://127.0.0.1:9333", timeout=2000)
            except Exception as e:
                self.error = e
                assert self.process.poll() is None, "the program exited"
                return False
            if self.browser.contexts and self.browser.contexts[0].pages:
                return True
            self.browser.close()  # connected before the window had its page
            return False

        try:
            until("window", connect, 90)
        except AssertionError:
            print(self.error)
            raise
        self.page = self.browser.contexts[0].pages[0]
        # Playwright takes every download for itself; the program has to show its own save window, as it does for a person
        self.browser.new_browser_cdp_session().send("Browser.setDownloadBehavior", {"behavior": "default"})
        self.page.wait_for_url("http://127.0.0.1:*/**", timeout=180_000)
        print(f"ready in {time.monotonic() - self.started:.1f} s")

    def close(self):
        subprocess.run(["taskkill", "/pid", str(self.process.pid)], check=True)  # the same message as the X button
        assert self.process.wait(60) == 0
        until("database stopped", lambda: not own_postgres())

    def crash(self):
        subprocess.run(["taskkill", "/f", "/pid", str(self.process.pid)], check=True)
        self.process.wait(30)
        until("window gone", lambda: not running("FinPlatform.exe"))


def powershell(script: str) -> str:
    return subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True, check=True).stdout


def own_postgres() -> bool:
    return "FinPlatform" in powershell("(Get-Process postgres -ErrorAction SilentlyContinue).Path")


def install(setup: str):
    subprocess.run([setup, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=True, timeout=600)
    assert APP.exists()


def main(setup: str):
    EVIDENCE.mkdir(exist_ok=True)
    home = Path("C:/Users/محمد تجربة")
    books = Path(os.environ["ProgramData"]) / "FinPlatform"
    try:
        install(setup)
        with sync_playwright() as pw:
            w = Window(pw, home)
            code = set_up(w.page)
            work(w.page)
            folder = next(books.iterdir())
            listening = powershell(
                "Get-NetTCPConnection -State Listen | Where-Object { (Get-Process -Id $_.OwningProcess).Path "
                "-like '*FinPlatform*' } | ForEach-Object LocalAddress"
            ).split()
            assert len(listening) >= 2 and set(listening) == {"127.0.0.1"}, listening
            access = subprocess.run(["icacls", folder], capture_output=True, text=True).stdout
            assert "Everyone" not in access and "BUILTIN\\Users" not in access, access
            second = subprocess.run([APP], timeout=60)
            assert second.returncode == 0 and len(running("FinPlatform.exe")) == 1, (second, running("FinPlatform.exe"))
            print("PASS first run, import, approval, local only, single window")

            w.crash()
            w = Window(pw, home)
            check_books(w.page)  # still signed in, nothing lost
            restore(folder, next((folder / "backups").glob("[0-9]*.dump")))
            w.close()
            print("PASS books survive a crash; the daily backup restores")

            install(setup)
            w = Window(pw, home)
            check_books(w.page)
            w.page.get_by_role("button", name="تسجيل الخروج").click()
            w.page.get_by_role("button", name="نسيت كلمة المرور").click()
            w.page.locator("[name=email]").fill(EMAIL)
            w.page.locator("[name=code]").fill(code)
            w.page.locator("[name=new]").fill(PASSWORD)
            w.page.get_by_role("button", name="تغيير كلمة المرور والدخول").click()
            assert w.page.get_by_test_id("recovery-code").inner_text() != code
            w.page.get_by_label("حفظت الرمز").check()
            w.page.get_by_role("button", name="متابعة").click()
            check_books(w.page)
            print("PASS update keeps the books; password recovery")

            save = native_save(home / "ملفاتي")
            identity(w.page)
            mine = save_backup(w.page, save)
            print("PASS a backup saved where the person chose")
            files(w.page, save)
            print("PASS logo and colours; statements and dashboard as PDF and HTML through the save window")
            restore(folder, mine)

            backup = Path(clear(w.page, company=True))
            assert backup.parent == folder / "backups", backup
            restore(folder, backup, live=False)
            assert Path(clear(w.page, company=False)).exists() and backup.exists()
            print("PASS one company and then everything cleared, each after a backup that restores")
            bring_back(w.page, mine)
            identity_kept = w.page.locator("aside img").get_attribute("src")
            assert identity_kept.startswith("data:image/png")
            w.page.get_by_role("link", name="الإدارة", exact=True).click()
            clear(w.page, company=True)
            bring_back(w.page, None)
            assert list((folder / "backups").glob("before-restore-*.dump"))
            w.close()
            print("PASS a saved backup on a first run, and the program's own copy, both brought back from the interface")

        subprocess.run([APP.parent / "unins000.exe", "/VERYSILENT", "/SUPPRESSMSGBOXES"], check=True)
        until("program removed", lambda: not APP.exists())
        assert (folder / "database" / "PG_VERSION").exists(), "uninstalling removed the books"
        print("PASS uninstall keeps the books")
    except BaseException:
        from PIL import ImageGrab

        ImageGrab.grab().save(EVIDENCE / "failure-screen.png")
        for log in books.glob("*/logs/*"):
            print(f"---- {log.name}", log.read_text("utf-8", "replace")[-6000:], sep="\n")
        raise
    finally:
        for log in books.glob("*/logs"):
            shutil.copytree(log, EVIDENCE / "logs", dirs_exist_ok=True)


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
            [APP.parent / "pgsql/bin/pg_restore.exe", "-h", "127.0.0.1", "-p", port, "-U", "fin", "-d", "restored",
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
