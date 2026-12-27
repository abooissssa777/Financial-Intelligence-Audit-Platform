import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db import get_engine

from .workbooks import chart, trial_balance

STRUCTURE = ["total_row", "label_row", "summary_account"]


def upload(api, path, content, kind="trial_balance", name="ميزان.xlsx", expect=201):
    return api("POST", f"{path}/imports", expect, data={"kind": kind}, files={"file": (name, content)})


def map_file(api, path, batch, expect=200, **extra):
    url = f"{path}/imports/{batch['id']}"
    p = api("GET", f"{url}/preview")
    body = {k: p[k] for k in ("sheet", "header_row", "header_rows")} | {"mapping": p["suggested"]} | extra
    return api("PUT", f"{url}/mapping", expect, json=body)


def year(w, start="2025-01-01"):
    w.mgr("POST", f"{w.path}/fiscal-years", 201, json={"name": start[:4], "start_date": start})
    return w.mgr("GET", f"{w.path}/fiscal-years")[0]["periods"]


def post_chart(w):
    b = map_file(w.acc, w.path, upload(w.acc, w.path, chart(), "chart_of_accounts"))
    assert b["summary"]["errors"] == 0, b["summary"]
    w.acc("POST", f"{w.path}/imports/{b['id']}/submit")
    return w.mgr("POST", f"{w.path}/imports/{b['id']}/approve", json={})


def ready(w, period, content=None, **extra):
    """Upload, map and exclude the repeated rows."""
    b = upload(w.acc, w.path, content or trial_balance())
    b = map_file(w.acc, w.path, b, period_id=period["id"], movement_scope="ytd", **extra)
    return w.acc("POST", f"{w.path}/imports/{b['id']}/exclude", json={"issue_codes": STRUCTURE, "excluded": True, "reason": "repeated rows"})


def code(response):
    return response["detail"]["code"]


def test_full_trial_balance_flow(world):
    w = world
    december = year(w)[-1]
    post_chart(w)
    accounts = w.exe("GET", f"{w.path}/accounts")
    assert len(accounts) == 27 and all(a["type"] for a in accounts)

    b = upload(w.acc, w.path, trial_balance(hierarchy=True))
    b = map_file(w.acc, w.path, b, period_id=december["id"], movement_scope="ytd")
    assert b["summary"]["row_issue_counts"]["summary_account"] == 5 and b["summary"]["row_issue_counts"]["total_row"] == 1
    url = f"{w.path}/imports/{b['id']}"
    assert code(w.acc("POST", f"{url}/submit", 409)) == "has_errors"
    b = w.acc("POST", f"{url}/exclude", json={"issue_codes": STRUCTURE, "excluded": True, "reason": "group rows"})
    s = b["summary"]
    assert (s["errors"], s["excluded"], s["accounts"], s["issues"]) == (0, 6, 22, []), s
    assert all(t["difference"] == "0.00" and t["debit"] == t["credit"] for t in s["totals"].values())
    # the allowance, accumulated depreciation and sales returns offset their sections, so their side is normal
    assert "unexpected_side" not in s["row_issue_counts"]

    w.acc("POST", f"{url}/submit")
    assert code(w.acc("POST", f"{url}/approve", 403, json={})) == "forbidden"
    assert w.mgr("POST", f"{url}/approve", json={})["status"] == "posted"

    [t] = w.aud("GET", f"{w.path}/trial-balances")
    full = w.aud("GET", f"{w.path}/trial-balances/{t['id']}")
    bank = next(x for x in full["lines"] if x["code"] == "1102")
    assert (bank["opening_debit"], bank["movement_debit"], bank["closing_debit"]) == ("1284310.75", "9412875.40", "1729766.00")
    src = w.exe("GET", f"{url}/rows/{bank['source_row_id']}")
    assert src["raw"][src["mapping"]["closing_debit"]] == "1729766" and src["filename"] == "ميزان.xlsx"
    original = w.aud("GET", f"{url}/file")
    assert original.content[:2] == b"PK"
    actions = [e["action"] for e in w.aud("GET", f"{w.path}/audit-log")]
    assert {"import.upload", "import.map", "import.exclude", "import.submit", "import.approve"} <= set(actions)
    assert w.mgr("GET", f"{w.path}/overview")["latest"]["id"] == t["id"]


def test_correction_keeps_source_and_is_audited(world):
    w = world
    december = year(w)[-1]
    post_chart(w)
    b = ready(w, december, trial_balance(change={"G7": 1729766.5}))
    codes = {i["code"] for i in b["summary"]["issues"]}
    assert "unbalanced" in codes and "control_total" in codes and b["summary"]["row_issue_counts"]["roll_forward"] == 1
    url = f"{w.path}/imports/{b['id']}"
    row = w.acc("GET", f"{url}/rows?show=errors")["rows"][0]
    body = {"field": "closing_debit", "value": "1,729,766.00", "reason": "typing error in export"}
    b = w.acc("PATCH", f"{url}/rows/{row['id']}", json=body)
    assert b["summary"]["errors"] == 0
    fixed = w.acc("GET", f"{url}/rows?show=corrected")["rows"][0]
    assert fixed["source"] == {"closing_debit": "1729766.5"} and fixed["corrections"] == {"closing_debit": "1,729,766.00"}
    entry = next(e for e in w.mgr("GET", f"{w.path}/audit-log") if e["action"] == "import.correct")
    assert entry["before"]["value"] == "1729766.5" and entry["reason"] == "typing error in export"
    # restoring the source text clears the correction
    w.acc("PATCH", f"{url}/rows/{row['id']}", json=body | {"value": "1729766.5"})
    assert w.acc("GET", f"{url}/rows?show=corrected")["total"] == 0


def test_replacement_needs_authorization_and_keeps_the_old_version(world):
    w = world
    december = year(w)[-1]
    post_chart(w)
    ids = []
    for _ in range(2):
        b = ready(w, december)
        w.acc("POST", f"{w.path}/imports/{b['id']}/submit")
        ids.append(b["id"])
    approve = [f"{w.path}/imports/{i}/approve" for i in ids]
    w.mgr("POST", approve[0], json={})
    assert w.mgr("GET", f"{w.path}/imports/{ids[1]}")["replaces"]
    assert code(w.mgr("POST", approve[1], 409, json={})) == "replace_required"
    assert code(w.mgr("POST", approve[1], 422, json={"replace": True})) == "reason_required"
    w.mgr("POST", approve[1], json={"replace": True, "reason": "final audited version"})
    versions = w.mgr("GET", f"{w.path}/trial-balances")
    assert sorted(v["is_active"] for v in versions) == [False, True]
    assert all(len(w.mgr("GET", f"{w.path}/trial-balances/{v['id']}")["lines"]) == 22 for v in versions)
    assert w.mgr("GET", f"{w.path}/imports/{ids[0]}")["status"] == "superseded"


def test_unknown_accounts_need_a_choice_and_stay_unclassified(world):
    w = world
    december = year(w)[-1]
    b = ready(w, december)
    assert b["summary"]["row_issue_counts"]["unknown_account"] == 22 and b["summary"]["errors"] == 22
    b = ready(w, december, create_missing_accounts=True)
    assert b["summary"]["errors"] == 0
    w.acc("POST", f"{w.path}/imports/{b['id']}/submit")
    w.mgr("POST", f"{w.path}/imports/{b['id']}/approve", json={})
    accounts = w.acc("GET", f"{w.path}/accounts")
    assert len(accounts) == 22 and not any(a["type"] for a in accounts)
    ids = [a["id"] for a in accounts if a["code"].startswith("1")]
    assert w.acc("POST", f"{w.path}/accounts/classify", json={"account_ids": ids, "class": "asset"}) == {"changed": 8}


def test_next_year_opening_is_compared_with_last_closing(world):
    w = world
    december = year(w)[-1]
    post_chart(w)
    b = ready(w, december)
    w.acc("POST", f"{w.path}/imports/{b['id']}/submit")
    w.mgr("POST", f"{w.path}/imports/{b['id']}/approve", json={})
    january = year(w, "2026-01-01")[0]
    b = ready(w, january)  # the same file again, so openings differ from last year's closings
    assert b["summary"]["errors"] == 0 and b["summary"]["row_issue_counts"]["opening_mismatch"] == 12


def test_chart_changes_need_authorization(world):
    w = world
    post_chart(w)
    b = map_file(w.acc, w.path, upload(w.acc, w.path, chart(change={"B7": "الصندوق الرئيسي"}), "chart_of_accounts"))
    assert b["summary"]["row_issue_counts"] == {"account_changes": 1, "section_missing": 16, "contra": 3}
    url = f"{w.path}/imports/{b['id']}"
    w.acc("POST", f"{url}/submit")
    assert code(w.mgr("POST", f"{url}/approve", 409, json={})) == "replace_required"
    w.mgr("POST", f"{url}/approve", json={"replace": True, "reason": "renamed"})
    assert next(a for a in w.mgr("GET", f"{w.path}/accounts") if a["code"] == "1101")["name_ar"] == "الصندوق الرئيسي"


def test_closed_period_blocks_posting(world):
    w = world
    december = year(w)[-1]
    post_chart(w)
    b = ready(w, december)
    w.acc("POST", f"{w.path}/imports/{b['id']}/submit")
    w.mgr("PATCH", f"{w.path}/periods/{december['id']}", json={"is_closed": True, "reason": "year end"})
    assert code(w.mgr("POST", f"{w.path}/imports/{b['id']}/approve", 409, json={})) == "period_closed"


def test_manager_cannot_approve_own_import_unless_allowed(world):
    w = world
    b = map_file(w.mgr, w.path, upload(w.mgr, w.path, chart(), "chart_of_accounts"))
    url = f"{w.path}/imports/{b['id']}"
    w.mgr("POST", f"{url}/submit")
    assert code(w.mgr("POST", f"{url}/approve", 403, json={})) == "separate_approver_required"
    w.admin("PATCH", f"/admin/companies/{w.a}", json={"require_separate_approver": False})
    w.mgr("POST", f"{url}/approve", json={})


def test_send_back_and_cancel(world):
    w = world
    b = map_file(w.acc, w.path, upload(w.acc, w.path, chart(), "chart_of_accounts"))
    url = f"{w.path}/imports/{b['id']}"
    w.acc("POST", f"{url}/submit")
    assert code(w.acc("POST", f"{url}/cancel", 409, json={"reason": "mistake"})) == "wrong_status"
    assert w.mgr("POST", f"{url}/send-back", json={"reason": "check names"})["status"] == "draft"
    assert w.acc("POST", f"{url}/cancel", json={"reason": "wrong file"})["status"] == "cancelled"


@pytest.mark.parametrize("mapping,expected", [
    ({"code": 0, "closing_debit": 1, "closing_credit": 1}, "mapping_column_twice"),
    ({"code": 0, "closing_balance": 99}, "mapping_invalid"),
    ({"code": 0, "bogus": 1}, "mapping_invalid"),
    ({"code": 0, "closing_debit": 1}, "mapping_pair_incomplete"),
])  # fmt: skip
def test_bad_mappings(world, mapping, expected):
    w = world
    december = year(w)[-1]
    b = upload(w.acc, w.path, trial_balance())
    r = map_file(w.acc, w.path, b, 422, mapping=mapping, period_id=december["id"], movement_scope="ytd")
    assert code(r) == expected


# --- security ---------------------------------------------------------------


def test_other_companies_are_invisible(world):
    w = world
    b = upload(w.acc, w.path, chart(), "chart_of_accounts")
    for path in ("", "/preview", "/file", "/rows"):
        assert code(w.outsider("GET", f"{w.path}/imports/{b['id']}{path}", 404)) == "not_found"
        # the right id through the wrong company is refused too
        assert code(w.outsider("GET", f"/companies/{w.b}/imports/{b['id']}{path}", 404)) == "not_found"
    w.outsider("GET", f"{w.path}/accounts", 404)
    w.admin("GET", f"{w.path}/accounts", 404)  # administering users gives no access to the books


def test_roles(world):
    w = world
    for api in (w.aud, w.exe):
        upload(api, w.path, chart(), "chart_of_accounts", expect=403)
        api("POST", f"{w.path}/accounts", 403, json={"code": "1", "name_en": "x"})
        api("POST", f"{w.path}/fiscal-years", 403, json={"name": "x", "start_date": "2025-01-01"})
    w.exe("GET", f"{w.path}/imports", 403)
    w.exe("GET", f"{w.path}/audit-log", 403)
    w.acc("GET", f"{w.path}/audit-log", 403)
    w.mgr("GET", "/admin/users", 403)


def test_sign_in_rules(world):
    w = world
    from .conftest import PASSWORD, Api

    assert w.acc.login.status_code == 200 and "HttpOnly" in w.acc.login.headers["set-cookie"]
    for _ in range(5):
        assert Api("exe@x.sa", "wrong password").login.status_code == 401
    assert Api("exe@x.sa").login.status_code == 401  # locked, and the answer looks the same
    assert Api("nobody@x.sa").login.json()["detail"]["code"] == "login_failed"

    w.admin("POST", "/admin/users", 422, json={"email": "n@x.com.sa", "full_name": "N", "password": "short"})
    n = w.admin("POST", "/admin/users", 201, json={"email": "N@x.com.sa", "full_name": "N", "password": PASSWORD})
    w.admin("PUT", f"/admin/users/{n['id']}/companies/{w.a}", json={"role": "accountant"})
    new = Api("n@x.com.sa")
    assert code(new("GET", f"{w.path}/accounts", 403)) == "must_change_password"
    new("POST", "/auth/password", json={"current": PASSWORD, "new": "another long password"})
    new("GET", f"{w.path}/accounts")
    w.admin("PATCH", f"/admin/users/{n['id']}", json={"is_active": False})
    new("GET", f"{w.path}/accounts", 401)

    w.acc.http.headers.pop("X-Requested-With")
    assert w.acc.http.post("/api/auth/logout").status_code == 400


def test_database_refuses_to_rewrite_history(world):
    w = world
    december = year(w)[-1]
    post_chart(w)
    b = ready(w, december)
    w.acc("POST", f"{w.path}/imports/{b['id']}/submit")
    w.mgr("POST", f"{w.path}/imports/{b['id']}/approve", json={})
    for sql in (
        "UPDATE audit_log SET reason = 'x'", "DELETE FROM audit_log", "TRUNCATE audit_log",
        "UPDATE import_files SET filename = 'x'", "UPDATE trial_balance_lines SET closing_debit = 0",
        "UPDATE import_rows SET excluded = true", "DELETE FROM import_rows",
    ):  # fmt: skip
        with pytest.raises(DBAPIError), get_engine().begin() as c:
            c.execute(text(sql))
