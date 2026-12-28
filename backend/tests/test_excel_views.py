"""Every Excel file the program makes opens in Excel without a repair. LibreOffice forgives what Excel does not, so the file itself is read."""

import io
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest
from openpyxl import Workbook, load_workbook

from app.importing import templates
from app.statement_file import settle_views

from .test_statements import CHOICES, books, confirm_lines  # noqa: F401
from .workbooks import save

NS = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
SPAN = {"start": "2025-01-01", "end": "2025-12-31"}


def view_faults(content: bytes) -> list[str]:
    """Selections in a pane that a sheet does not have, or twice in the same one: what Excel repairs as "View"."""
    faults = []
    with ZipFile(io.BytesIO(content)) as z:
        for name in (n for n in z.namelist() if n.startswith("xl/worksheets/sheet")):
            for view in ElementTree.fromstring(z.read(name)).iterfind(".//x:sheetView", NS):
                pane = view.find("x:pane", NS)
                x, y = (float(pane.get(k, 0)) > 0 if pane is not None else False for k in ("xSplit", "ySplit"))
                there = {"topLeft"} | ({"topRight"} if x else set()) | ({"bottomLeft"} if y else set()) | ({"bottomRight"} if x and y else set())
                used = [s.get("pane", "topLeft") for s in view.iterfind("x:selection", NS)]
                if len(used) != len(set(used)) or not set(used) <= there or (pane is not None and pane.get("activePane", "topLeft") not in there):
                    faults.append(f"{name}: panes {sorted(there)}, selections {used}")
    return faults


def test_the_fault_is_recognised_and_settled():
    wb = Workbook()
    released, twice, plain = wb.active, wb.create_sheet(), wb.create_sheet()
    released.freeze_panes = "B3"
    released.freeze_panes = None
    twice.freeze_panes = "B3"
    twice.freeze_panes = "B9"
    plain["A1"] = 1
    assert len(view_faults(save(wb))) == 2
    settle_views(wb)
    assert not view_faults(save(wb))
    assert (released.freeze_panes, twice.freeze_panes, plain.freeze_panes) == (None, "B9", None)


@pytest.mark.parametrize("lang", ["ar", "en"])
def test_templates(lang):
    files = [templates.chart_of_accounts(lang), templates.trial_balance(lang, [("1", "x")]), templates.customer_ageing(lang)]
    files += [templates.partner_balances(lang, k) for k in ("customer_balances", "supplier_balances")]
    for name, content in files:
        assert not view_faults(content), name


@pytest.mark.parametrize("lang", ["ar", "en"])
def test_reports(books, lang):  # noqa: F811
    w = books
    confirm_lines(w, **CHOICES)
    for path in ("statements/file", "analysis/file"):
        content = w.exe("GET", f"{w.path}/{path}", params=SPAN | {"lang": lang}).content
        assert not view_faults(content), path


def test_the_trial_balance_shows_five_amounts_and_folds_the_rest(books):  # noqa: F811
    w = books
    confirm_lines(w, **CHOICES)
    wb = load_workbook(io.BytesIO(w.exe("GET", f"{w.path}/statements/file", params=SPAN | {"lang": "en"}).content))
    ws = wb["Trial balance"]
    top = next(r for r in range(1, 20) if ws.cell(r, 2).value == "Account code")
    seen, folded = [], []
    for c in range(7, ws.max_column + 1):
        d = ws.column_dimensions[ws.cell(1, c).column_letter]
        (folded if d.hidden else seen).append(ws.cell(top, c).value.replace("\n", " "))
        assert d.hidden == (d.outlineLevel == 1)
    assert seen == ["Balance 2024-12-31", "Balance 2025-12-31", "Auditor's adjustment debit", "Auditor's adjustment credit", "Adjusted balance 2025-12-31"]
    assert folded == ["Debits to 2025-12-31", "Credits to 2025-12-31", "Change to 2025-12-31"]
