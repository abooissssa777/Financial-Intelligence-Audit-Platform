"""Taking back an approval, and approving the statements. Every company and figure here is fictional."""

import io

import pytest
from openpyxl import load_workbook
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db import get_engine
from app.reporting import build
from app.routers import statements

from .test_flow import code, post_chart, ready, year
from .test_statements import CHOICES, books, confirm_lines, post, report, row  # noqa: F401

SPAN = {"start": "2025-01-01", "end": "2025-12-31"}


def actions(w):
    return [e["action"] for e in w.mgr("GET", f"{w.path}/audit-log")]


def test_undoing_an_approval_returns_an_editable_draft(world):
    w = world
    december = year(w)[-1]
    post_chart(w)
    posted = post(w, ready(w, december))
    url = f"{w.path}/imports/{posted['id']}"
    assert code(w.acc("POST", f"{url}/undo", 403, json={"reason": "wrong file"})) == "forbidden"
    w.mgr("POST", f"{url}/undo", 422, json={"reason": ""})
    draft = w.mgr("POST", f"{url}/undo", 201, json={"reason": "approved by mistake"})
    assert (draft["status"], draft["id"] != posted["id"], draft["replaces"]) == ("draft", True, None)
    assert draft["summary"]["errors"] == 0 and draft["summary"]["excluded"] == posted["summary"]["excluded"]
    assert draft["decision_note"] == "approved by mistake"

    # It left the statements, and what was posted is still there to read
    assert w.exe("GET", f"{w.path}/statements/periods")[0]["periods"][0]["missing"] == ["2025-12-31"]
    old = w.mgr("GET", url)
    assert (old["status"], old["decision_note"]) == ("undone", "approved by mistake")
    [t] = w.mgr("GET", f"{w.path}/trial-balances")
    assert not t["is_active"] and len(w.mgr("GET", f"{w.path}/trial-balances/{t['id']}")["lines"]) == 22
    entry = next(e for e in w.mgr("GET", f"{w.path}/audit-log") if e["action"] == "import.undo")
    assert entry["reason"] == "approved by mistake" and entry["before"]["status"] == "posted" and entry["after"]["draft"] == draft["id"]
    assert code(w.mgr("POST", f"{url}/undo", 409, json={"reason": "again please"})) == "wrong_status"
    with pytest.raises(DBAPIError, match="frozen"), get_engine().begin() as c:
        c.execute(text("UPDATE import_rows SET excluded = true WHERE batch_id = :b"), {"b": posted["id"]})

    # The draft can be corrected and approved again, or cancelled
    first = w.acc("GET", f"{w.path}/imports/{draft['id']}/rows")["rows"][0]
    w.acc("PATCH", f"{w.path}/imports/{draft['id']}/rows/{first['id']}", json={"field": "name", "value": "الصندوق", "reason": "clearer name"})
    again = post(w, draft)
    assert again["status"] == "posted"
    assert w.exe("GET", f"{w.path}/statements/periods")[0]["periods"][0]["missing"] == []
    last = w.mgr("POST", f"{w.path}/imports/{again['id']}/undo", 201, json={"reason": "not ours"})
    assert w.acc("POST", f"{w.path}/imports/{last['id']}/cancel", json={"reason": "not ours"})["status"] == "cancelled"


def test_undo_respects_closed_periods_and_the_chart(world):
    w = world
    december = year(w)[-1]
    chart = post_chart(w)
    assert code(w.mgr("POST", f"{w.path}/imports/{chart['id']}/undo", 409, json={"reason": "no such thing"})) == "wrong_status"
    b = post(w, ready(w, december))
    w.mgr("PATCH", f"{w.path}/periods/{december['id']}", json={"is_closed": True, "reason": "year end"})
    assert code(w.mgr("POST", f"{w.path}/imports/{b['id']}/undo", 409, json={"reason": "too late"})) == "period_closed"


def approve(w, expect=201, **extra):
    return w.mgr("POST", f"{w.path}/statements/approval", expect, json=SPAN | extra)


def test_approved_statements_stay_as_they_were(books):  # noqa: F811
    w = books
    assert code(approve(w, 409)) == "statements_blocked"
    confirm_lines(w, **CHOICES)
    before = report(w.exe, w)
    assert code(w.acc("POST", f"{w.path}/statements/approval", 403, json=SPAN)) == "forbidden"
    assert code(approve(w, 409)) == "approval_points"  # customers and suppliers are not imported
    a = approve(w, accept_points=True, note="board of partners")
    assert a["by"] == "mgr" and code(approve(w, 409, accept_points=True)) == "already_approved"
    now = report(w.exe, w)
    assert now["statements"] == before["statements"] and now["approval"]["id"] == a["id"] and not now["approval"]["changed"]
    assert next(p for p in w.exe("GET", f"{w.path}/statements/periods")[0]["periods"])["approved"]
    get = lambda lang="ar": w.exe("GET", f"{w.path}/statements/file", params=SPAN | {"lang": lang}).content
    file = get()
    sheet = load_workbook(io.BytesIO(file))["المركز المالي"]
    top = " ".join(str(c.value) for r in sheet.iter_rows(max_row=8) for c in r if c.value)
    assert "اعتمدها mgr" in top and "مسودة" not in top

    # Moving an account afterwards changes the books, not what was approved, and the page says so
    accounts = {x["code"]: x["id"] for x in w.acc("GET", f"{w.path}/statement-lines")["accounts"]}
    w.acc("PUT", f"{w.path}/statement-lines", json={"lines": {accounts["1401"]: "tax_receivable"}})
    later = report(w.exe, w)
    assert later["statements"] == before["statements"] and later["approval"]["changed"] and get() == file and get("en") != file
    assert report(w.exe, w, compare="last_year")["compare"] == "year_end"

    # What it rests on can be neither undone nor replaced until the approval is
    [t] = w.mgr("GET", f"{w.path}/trial-balances")
    held = w.mgr("GET", f"{w.path}/trial-balances/{t['id']}")
    batch = next(b for b in w.mgr("GET", f"{w.path}/imports") if b["kind"] == "trial_balance")
    refused = w.mgr("POST", f"{w.path}/imports/{batch['id']}/undo", 409, json={"reason": "approved by mistake"})
    assert refused["detail"] == {"code": "statements_approved", "params": {"start": "2025-01-01", "end": "2025-12-31"}}
    other = ready(w, w.december)
    w.acc("POST", f"{w.path}/imports/{other['id']}/submit")
    assert code(w.mgr("POST", f"{w.path}/imports/{other['id']}/approve", 409, json={"replace": True, "reason": "newer"})) == "statements_approved"
    assert w.mgr("GET", f"{w.path}/trial-balances/{t['id']}") == held

    url = f"{w.path}/statements/approval/{a['id']}/undo"
    assert code(w.acc("POST", url, 403, json={"reason": "one more entry"})) == "forbidden"
    w.mgr("POST", url, json={"reason": "one more entry"})
    assert code(w.mgr("POST", url, 409, json={"reason": "one more entry"})) == "approval_undone"
    open_ = report(w.exe, w)
    assert "approval" not in open_ and row(open_, "position", "tax_receivable")[0]
    w.mgr("POST", f"{w.path}/imports/{batch['id']}/undo", 201, json={"reason": "approved by mistake"})
    assert {"statements.approve", "statements.undo_approval", "import.undo"} <= set(actions(w))
    for change in ("DELETE FROM statement_approvals", "UPDATE statement_approvals SET report = '{}'"):
        with pytest.raises(DBAPIError, match="approved statements"), get_engine().begin() as c:
            c.execute(text(change))


def test_statements_with_an_error_cannot_be_approved(books, monkeypatch):  # noqa: F811
    w = books
    confirm_lines(w, **CHOICES)
    monkeypatch.setattr(statements, "build", lambda *a, **k: build(*a, **k) | {"issues": [{"code": "st_unbalanced", "severity": "error", "field": None, "params": {}}]})
    assert code(approve(w, 409, accept_points=True)) == "approval_errors"
