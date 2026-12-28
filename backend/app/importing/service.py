"""Import workflow: store the file, map columns, validate, correct, submit, approve, post."""

import hashlib
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import Request
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.orm import Session, undefer

from .. import audit
from ..approvals import refuse_when_approved
from ..config import get_settings
from ..engine import ageing, chart, classes, partners
from ..engine import trial_balance as tb
from ..engine.lines import allowed
from ..engine.numbers import clean_text
from ..errors import fail
from ..models import (
    PARTNER_KINDS,
    Account,
    BatchStatus,
    Company,
    FiscalPeriod,
    ImportBatch,
    ImportFile,
    ImportKind,
    ImportRow,
    PartnerBalance,
    PartnerBalanceLine,
    TrialBalance,
    TrialBalanceLine,
)
from ..security import Scope
from .columns import headers
from .reader import Sheet, UnreadableFile, read_file

EDITABLE = (BatchStatus.uploaded, BatchStatus.draft)


ENGINES = {
    ImportKind.trial_balance: tb, ImportKind.chart_of_accounts: chart,
    ImportKind.customer_balances: partners, ImportKind.supplier_balances: partners,
    ImportKind.customer_ageing: ageing,
}  # fmt: skip


def fields_for(kind: str) -> tuple[str, ...]:
    return ENGINES[kind].FIELDS


def get_batch(db: Session, scope: Scope, batch_id: uuid.UUID, *, lock: bool = False) -> ImportBatch:
    q = select(ImportBatch).where(ImportBatch.id == batch_id, ImportBatch.company_id == scope.company.id)
    batch = db.scalar(q.with_for_update().execution_options(populate_existing=True) if lock else q)
    if not batch:
        raise fail(404, "not_found")
    return batch


def editable(db: Session, scope: Scope, batch_id: uuid.UUID, statuses=EDITABLE) -> ImportBatch:
    batch = get_batch(db, scope, batch_id, lock=True)
    if batch.status not in statuses:
        raise fail(409, "wrong_status", status=batch.status)
    return batch


def _log(db: Session, request: Request, scope: Scope, action: str, batch: ImportBatch, **kw) -> None:
    audit.record(
        db, request, action, "import", batch.id, user_id=scope.user.id, company_id=scope.company.id, **kw
    )


def sheets_of(db: Session, batch: ImportBatch) -> list[Sheet]:
    file = db.scalar(select(ImportFile).options(undefer(ImportFile.content)).where(ImportFile.id == batch.file_id))
    return read_file(file.filename, file.content, get_settings().max_rows)


def upload(db: Session, request: Request, scope: Scope, kind: str, filename: str, content: bytes) -> ImportBatch:
    try:
        read_file(filename, content, get_settings().max_rows)
    except UnreadableFile as e:
        raise fail(422, e.code, **e.params) from e
    file = ImportFile(
        company_id=scope.company.id, filename=filename[-300:], sha256=hashlib.sha256(content).hexdigest(),
        size=len(content), content=content, uploaded_by=scope.user.id,
    )  # fmt: skip
    db.add(file)
    db.flush()
    batch = ImportBatch(company_id=scope.company.id, file_id=file.id, kind=kind, created_by=scope.user.id)
    db.add(batch)
    db.flush()
    _log(db, request, scope, "import.upload", batch, after={"file": file.filename, "sha256": file.sha256, "kind": kind})
    return batch


def apply_mapping(
    db: Session, request: Request, scope: Scope, batch: ImportBatch, *, sheet: str, header_row: int, header_rows: int,
    mapping: dict[str, int], period_id: uuid.UUID | None, movement_scope: str | None, create_missing_accounts: bool,
) -> None:  # fmt: skip
    source = next((s for s in sheets_of(db, batch) if s.name == sheet), None)
    if not source or header_row + header_rows > len(source.rows):
        raise fail(422, "sheet_or_header_invalid")
    width = len(source.rows[0])
    if set(mapping) - set(fields_for(batch.kind)) or any(not 0 <= c < width for c in mapping.values()):
        raise fail(422, "mapping_invalid")
    if len(set(mapping.values())) != len(mapping):
        raise fail(422, "mapping_column_twice")
    is_tb = batch.kind == ImportKind.trial_balance
    dated = batch.kind != ImportKind.chart_of_accounts
    problem = ENGINES[batch.kind].check_mapping(set(mapping))
    if problem:
        raise fail(422, problem)
    if dated:
        period = db.scalar(
            select(FiscalPeriod).where(FiscalPeriod.id == period_id, FiscalPeriod.company_id == scope.company.id)
        )
        if not period:
            raise fail(422, "period_required")
        if period.is_closed:
            raise fail(409, "period_closed")
        if is_tb and movement_scope is None:
            raise fail(422, "movement_scope_required")
    choices = {}
    if batch.kind == ImportKind.customer_ageing:
        if (bands := ageing.bands_of(mapping, headers(source.rows, header_row, header_rows))) is None:
            raise fail(422, "ageing_bands")
        choices = {"bands": bands}
    before = _settings(batch)
    batch.sheet, batch.header_row, batch.header_rows, batch.mapping = sheet, header_row, header_rows, mapping
    batch.period_id = period_id if dated else None
    batch.movement_scope = movement_scope if is_tb else None
    batch.create_missing_accounts = is_tb and create_missing_accounts
    batch.status = BatchStatus.draft
    batch.choices = choices
    # Remapping restarts from the untouched file. Earlier corrections stay in the audit log.
    db.execute(delete(ImportRow).where(ImportRow.batch_id == batch.id))
    start = header_row - 1 + header_rows
    # Prepared lines of the template that nobody filled in hold a class and a parent but no account
    told = {c for f, c in mapping.items() if dated or f not in ("type", "group", "parent_code", "level", "line")}
    hints = set() if dated else set(mapping.values()) - told
    rows = [
        {"id": uuid.uuid4(), "batch_id": batch.id, "row_no": n + 1, "raw": r, "corrections": {}, "issues": []}
        for n, r in enumerate(source.rows)
        if n >= start and any(c.strip() for i, c in enumerate(r) if i not in hints)
    ]
    if rows:
        db.execute(insert(ImportRow), rows)
    _log(db, request, scope, "import.map", batch, before=before, after=_settings(batch))
    revalidate(db, scope.company, batch)


def _settings(b: ImportBatch) -> dict:
    return {
        "sheet": b.sheet, "header_row": b.header_row, "header_rows": b.header_rows, "mapping": b.mapping,
        "period_id": str(b.period_id) if b.period_id else None, "movement_scope": b.movement_scope,
        "create_missing_accounts": b.create_missing_accounts,
    }  # fmt: skip


def rows_of(db: Session, batch: ImportBatch) -> list[ImportRow]:
    return list(db.scalars(select(ImportRow).where(ImportRow.batch_id == batch.id).order_by(ImportRow.row_no)))


def effective(row: ImportRow, mapping: dict[str, int]) -> dict[str, str]:
    return {f: row.corrections.get(f, row.raw[c]) for f, c in mapping.items()}


def _previous_closing(db: Session, company: Company, batch: ImportBatch) -> dict[str, Decimal] | None:
    """Prior balances the opening column should repeat, or None when nothing is comparable."""
    period = db.get(FiscalPeriod, batch.period_id)
    start = period.start_date if batch.movement_scope == "month" else period.fiscal_year.start_date
    lines = db.execute(
        select(Account.code, Account.type, TrialBalanceLine.closing_debit - TrialBalanceLine.closing_credit)
        .join(TrialBalanceLine, TrialBalanceLine.account_id == Account.id)
        .join(TrialBalance, TrialBalance.id == TrialBalanceLine.trial_balance_id)
        .join(FiscalPeriod, FiscalPeriod.id == TrialBalance.period_id)
        .where(
            TrialBalance.company_id == company.id, TrialBalance.is_active,
            FiscalPeriod.end_date == start - timedelta(days=1),
        )  # fmt: skip
    ).all()
    if not lines:
        return None
    if start == period.fiscal_year.start_date:
        # Income and expenses restart at zero and close into equity, so only these stay comparable
        return {c: n for c, kind, n in lines if kind in ("asset", "liability")}
    return {c: n for c, _, n in lines}


def stored_fields(a: Account) -> dict:
    return {f: getattr(a, f) for f in chart.STORED}


def open_groups(db: Session, company: Company, batch: ImportBatch) -> list[dict]:
    """Accounts the file does not fully classify, gathered for the user to settle group by group."""
    chart_ = _chart(db, company, batch)
    return chart_.groups() if chart_ else []


def _chart(db: Session, company: Company, batch: ImportBatch) -> chart.Chart | None:
    if batch.kind != ImportKind.chart_of_accounts or not batch.mapping:
        return None
    source = [tb.SourceRow(r.row_no, effective(r, batch.mapping), r.raw, r.excluded) for r in rows_of(db, batch)]
    accounts = db.scalars(select(Account).where(Account.company_id == company.id))
    return chart.Chart(source, {a.code: stored_fields(a) for a in accounts}, set(batch.mapping), batch.choices)


def statement_lines(db: Session, company: Company, batch: ImportBatch) -> list[dict]:
    chart_ = _chart(db, company, batch)
    return chart_.placements() if chart_ else []


def choose(db: Session, request: Request, scope: Scope, batch: ImportBatch, choices: dict[str, str | None]) -> None:
    if batch.kind != ImportKind.chart_of_accounts:
        raise fail(422, "class_invalid")
    if placed := {k[2:]: v for k, v in choices.items() if k.startswith("l:") and v is not None}:
        types = {a["code"]: a["type"] for a in statement_lines(db, scope.company, batch)}
        for account, line in placed.items():
            if account not in types or not allowed(line, types[account]):
                raise fail(422, "line_not_allowed", code=account)
    choices_of_class = {k: v for k, v in choices.items() if not k.startswith("l:")}
    if any(k[:2] not in ("a:", "v:", "g:", "p:") or (v is not None and not classes.parse(v)) for k, v in choices_of_class.items()):
        raise fail(422, "class_invalid")
    before = {k: batch.choices.get(k) for k in choices}
    batch.choices = {k: v for k, v in (batch.choices | choices).items() if v is not None}
    _log(db, request, scope, "import.classify", batch, before=before, after=choices)
    revalidate(db, scope.company, batch)


def _control_balance(db: Session, company: Company, batch: ImportBatch) -> Decimal | None:
    """What the trial balance of the same date shows for all these partners together, once its accounts are mapped."""
    return db.scalar(
        select(func.sum(TrialBalanceLine.closing_debit - TrialBalanceLine.closing_credit))
        .join(TrialBalance, TrialBalance.id == TrialBalanceLine.trial_balance_id)
        .join(Account, Account.id == TrialBalanceLine.account_id)
        .where(
            TrialBalance.company_id == company.id, TrialBalance.is_active, TrialBalance.period_id == batch.period_id,
            Account.statement_line == partners.CONTROL_LINE.get(batch.kind, ageing.CONTROL_LINE),
        )
    )  # fmt: skip


def analyse(db: Session, company: Company, batch: ImportBatch, rows: list[ImportRow]):
    """Run the deterministic engine. Returns (lines, row issues, batch issues, totals)."""
    source = [tb.SourceRow(r.row_no, effective(r, batch.mapping), r.raw, r.excluded) for r in rows]
    if batch.kind == ImportKind.customer_ageing:
        control = _control_balance(db, company, batch)
        return ageing.validate(source, set(batch.mapping), batch.choices["bands"], company.balance_tolerance, control)
    if batch.kind in PARTNER_KINDS:
        return partners.validate(
            source, set(batch.mapping), batch.kind == ImportKind.customer_balances, company.balance_tolerance,
            _control_balance(db, company, batch),
        )  # fmt: skip
    accounts = {a.code: a for a in db.scalars(select(Account).where(Account.company_id == company.id))}
    if batch.kind == ImportKind.chart_of_accounts:
        existing = {c: stored_fields(a) for c, a in accounts.items()}
        return *chart.validate(source, existing, set(batch.mapping), batch.choices), {}
    result = tb.validate(
        source,
        tb.Context(
            mapped=set(batch.mapping),
            tolerance=company.balance_tolerance,
            accounts={c: a.type for c, a in accounts.items()},
            group_codes={a.parent_code for a in accounts.values() if a.parent_code},
            contra_codes={c for c, a in accounts.items() if a.is_contra},
            inactive_codes={c for c, a in accounts.items() if not a.is_active},
            create_missing=batch.create_missing_accounts,
            previous_closing=_previous_closing(db, company, batch),
        ),
    )
    return result.lines, result.row_issues, result.issues, result.totals


def revalidate(db: Session, company: Company, batch: ImportBatch):
    db.flush()
    rows = rows_of(db, batch)
    lines, row_issues, batch_issues, totals = analyse(db, company, batch, rows)
    changed = []
    counts: dict[str, int] = {}
    for r in rows:
        issues = row_issues.get(r.row_no, [])
        for i in issues:
            counts[i["code"]] = counts.get(i["code"], 0) + 1
        has_error = any(i["severity"] == "error" for i in issues)
        if issues != r.issues or has_error != r.has_error:
            changed.append({"id": r.id, "issues": issues, "has_error": has_error})
    if changed:
        db.execute(update(ImportRow), changed)
        db.expire_all()
    every = batch_issues + [i for v in row_issues.values() for i in v]
    batch.summary = {
        "rows": len(rows),
        "excluded": sum(r.excluded for r in rows),
        "accounts": len(lines),
        "errors": sum(i["severity"] == "error" for i in every),
        "warnings": sum(i["severity"] == "warning" for i in every),
        "issues": batch_issues,
        "row_issue_counts": counts,
        "totals": totals,
        "types": dict(Counter(ln.type or "null" for ln in lines)) if batch.kind == ImportKind.chart_of_accounts else {},
        "closing_derived": any(getattr(ln, "closing_derived", False) for ln in lines),
    }
    db.flush()
    return rows, lines


def correct(
    db: Session, request: Request, scope: Scope, batch: ImportBatch, row_id: uuid.UUID, field: str, value: str, reason: str
) -> None:  # fmt: skip
    row = db.scalar(select(ImportRow).where(ImportRow.id == row_id, ImportRow.batch_id == batch.id))
    if not row:
        raise fail(404, "not_found")
    if field not in (batch.mapping or {}):
        raise fail(422, "mapping_invalid")
    source, before = row.raw[batch.mapping[field]], effective(row, batch.mapping)[field]
    corrections = {k: v for k, v in row.corrections.items() if k != field}
    if value != source:
        corrections[field] = value
    row.corrections = corrections
    _log(
        db, request, scope, "import.correct", batch, reason=reason,
        before={"row": row.row_no, "field": field, "value": before},
        after={"row": row.row_no, "field": field, "value": value, "source_value": source},
    )  # fmt: skip
    revalidate(db, scope.company, batch)


def exclude(
    db: Session, request: Request, scope: Scope, batch: ImportBatch, *, row_ids: list[uuid.UUID], issue_codes: list[str],
    excluded: bool, reason: str,
) -> int:  # fmt: skip
    chosen = set(row_ids)
    rows = [
        r
        for r in rows_of(db, batch)
        if r.excluded != excluded and (r.id in chosen or any(i["code"] in issue_codes for i in r.issues))
    ]
    for r in rows:
        r.excluded, r.exclusion_reason = excluded, reason if excluded else None
    if rows:
        action = "import.exclude" if excluded else "import.include"
        _log(db, request, scope, action, batch, after={"rows": [r.row_no for r in rows]}, reason=reason)
        revalidate(db, scope.company, batch)
    return len(rows)


def submit(db: Session, request: Request, scope: Scope, batch: ImportBatch) -> None:
    revalidate(db, scope.company, batch)
    if batch.summary["errors"]:
        raise fail(409, "has_errors", count=batch.summary["errors"])
    batch.status, batch.submitted_by, batch.submitted_at = BatchStatus.submitted, scope.user.id, datetime.now(UTC)
    _log(db, request, scope, "import.submit", batch, after={"totals": batch.summary["totals"]})


def _decide(batch: ImportBatch, scope: Scope, status: str, note: str | None) -> None:
    batch.status, batch.decision_note = status, note
    batch.decided_by, batch.decided_at = scope.user.id, datetime.now(UTC)


def send_back(db: Session, request: Request, scope: Scope, batch: ImportBatch, reason: str) -> None:
    _decide(batch, scope, BatchStatus.draft, reason)
    _log(db, request, scope, "import.send_back", batch, reason=reason)


def cancel(db: Session, request: Request, scope: Scope, batch: ImportBatch, reason: str) -> None:
    _decide(batch, scope, BatchStatus.cancelled, reason)
    _log(db, request, scope, "import.cancel", batch, reason=reason)


def undo(db: Session, request: Request, scope: Scope, batch: ImportBatch, reason: str) -> ImportBatch:
    """Take back an approval. What was posted is kept as history, and a new draft with the same rows takes its place."""
    if batch.kind == ImportKind.chart_of_accounts:
        raise fail(409, "wrong_status", status=batch.status)
    db.scalar(select(Company).where(Company.id == scope.company.id).with_for_update())
    _open_period(db, batch)
    refuse_when_approved(db, scope.company.id, batch.id)
    model = PartnerBalance if batch.kind in PARTNER_KINDS else TrialBalance
    posted = db.scalar(select(model).where(model.batch_id == batch.id))
    posted.is_active = False
    same = (
        "company_id", "file_id", "kind", "sheet", "header_row", "header_rows", "mapping", "period_id", "movement_scope",
        "create_missing_accounts", "choices", "created_by",
    )  # fmt: skip
    draft = ImportBatch(id=uuid.uuid4(), status=BatchStatus.draft, decision_note=reason, **{f: getattr(batch, f) for f in same})
    db.add(draft)
    db.flush()
    kept = ("row_no", "raw", "corrections", "excluded", "exclusion_reason", "issues", "has_error")
    db.execute(
        insert(ImportRow),
        [{"id": uuid.uuid4(), "batch_id": draft.id, **{f: getattr(r, f) for f in kept}} for r in rows_of(db, batch)],
    )
    before = {"status": batch.status, "approved_by": str(batch.decided_by), "approved_at": batch.decided_at.isoformat()}
    _decide(batch, scope, BatchStatus.undone, reason)
    _log(db, request, scope, "import.undo", batch, reason=reason, before=before, after={"status": batch.status, "draft": str(draft.id)})
    db.flush()
    revalidate(db, scope.company, draft)
    return draft


def approve(
    db: Session, request: Request, scope: Scope, batch: ImportBatch, *, replace: bool, reason: str | None
) -> None:
    company = db.scalar(select(Company).where(Company.id == scope.company.id).with_for_update())
    if company.require_separate_approver and scope.user.id in (batch.created_by, batch.submitted_by):
        raise fail(403, "separate_approver_required")
    if replace and not (reason or "").strip():
        raise fail(422, "reason_required")
    # The chart of accounts or company settings may have changed since submission
    rows, lines = revalidate(db, company, batch)
    if batch.summary["errors"]:
        raise fail(409, "has_errors", count=batch.summary["errors"])
    if batch.kind == ImportKind.chart_of_accounts:
        _post_accounts(db, request, scope, batch, lines, replace, reason)
    elif batch.kind in PARTNER_KINDS:
        _post_partners(db, request, scope, batch, rows, lines, replace, reason)
    else:
        _post_trial_balance(db, request, scope, batch, rows, lines, replace, reason)
    _decide(batch, scope, BatchStatus.posted, reason)
    _log(db, request, scope, "import.approve", batch, reason=reason, after={"summary": batch.summary})


def _post_accounts(db, request, scope: Scope, batch, lines: list[chart.ChartLine], replace: bool, reason) -> None:
    existing = {a.code: a for a in db.scalars(select(Account).where(Account.company_id == scope.company.id))}
    diffs = {}
    for ln in lines:
        a = existing.get(ln.code)
        if not a:
            db.add(
                Account(
                    company_id=scope.company.id, code=ln.code, name_ar=ln.name_ar, name_en=ln.name_en,
                    type=ln.type, section=ln.section, is_contra=bool(ln.is_contra),
                    group_name=ln.group_name, parent_code=ln.parent_code, statement_line=ln.statement_line,
                    source_batch_id=batch.id,
                )  # fmt: skip
            )
            continue
        old = stored_fields(a)
        if new := chart.changes(ln, old):
            diffs[ln.code] = ({f: old[f] for f in new}, new)
    # Giving a line to an account that had none replaces nothing
    replaced = sum(any(f != "statement_line" or v for f, v in before.items()) for before, _ in diffs.values())
    if replaced and not replace:
        raise fail(409, "replace_required", kind="accounts", count=replaced)
    for code, (before, new) in diffs.items():
        for f, v in new.items():
            setattr(existing[code], f, v)
        audit.record(
            db, request, "account.update", "account", existing[code].id, user_id=scope.user.id,
            company_id=scope.company.id, before={"code": code, **before}, after={"code": code, **new}, reason=reason,
        )  # fmt: skip


def _open_period(db: Session, batch: ImportBatch) -> FiscalPeriod:
    period = db.scalar(select(FiscalPeriod).where(FiscalPeriod.id == batch.period_id).with_for_update())
    if period.is_closed:
        raise fail(409, "period_closed")
    return period


def _supersede(db, request, scope: Scope, batch, entity: str, current, replace: bool, reason) -> None:
    """The earlier version stays readable in full; it only stops being the active one."""
    if not current:
        return
    if not replace:
        raise fail(409, "replace_required", kind=entity, posted_at=current.posted_at.isoformat())
    refuse_when_approved(db, scope.company.id, current.batch_id)
    current.is_active = False
    current.batch.status = BatchStatus.superseded
    audit.record(
        db, request, f"{entity}.supersede", entity, current.id, user_id=scope.user.id, company_id=scope.company.id,
        before={"is_active": True}, after={"is_active": False, "replaced_by_import": str(batch.id)}, reason=reason,
    )  # fmt: skip
    db.flush()


def active_partners(db: Session, company_id: uuid.UUID, period_id: uuid.UUID, kind: str) -> PartnerBalance | None:
    return db.scalar(
        select(PartnerBalance).where(
            PartnerBalance.company_id == company_id, PartnerBalance.period_id == period_id,
            PartnerBalance.kind == kind, PartnerBalance.is_active,
        )
    )  # fmt: skip


def _post_partners(db, request, scope: Scope, batch, rows, lines: list[partners.PartnerLine | ageing.AgeingLine], replace: bool, reason) -> None:
    period = _open_period(db, batch)
    cid = scope.company.id
    current = active_partners(db, cid, period.id, batch.kind)
    _supersede(db, request, scope, batch, "partner_balance", current, replace, reason)
    bands = [{k: b[k] for k in ("label", "first", "last")} for b in batch.choices.get("bands", [])] or None
    posted = PartnerBalance(id=uuid.uuid4(), company_id=cid, period_id=period.id, batch_id=batch.id, kind=batch.kind, bands=bands)
    db.add(posted)
    db.flush()
    row_ids = {r.row_no: r.id for r in rows}
    db.execute(
        insert(PartnerBalanceLine),
        [
            {
                "id": uuid.uuid4(), "company_id": cid, "partner_balance_id": posted.id, "source_row_id": row_ids[ln.row_no],
                "name": ln.name, "balance": ln.balance, "amounts": ln.amounts if bands else None,
            }
            for ln in lines
        ],
    )  # fmt: skip


def _post_trial_balance(db, request, scope: Scope, batch, rows, lines: list[tb.Line], replace: bool, reason) -> None:
    cid = scope.company.id
    period = _open_period(db, batch)
    current = db.scalar(
        select(TrialBalance).where(
            TrialBalance.company_id == cid, TrialBalance.period_id == period.id, TrialBalance.is_active
        )
    )
    _supersede(db, request, scope, batch, "trial_balance", current, replace, reason)
    ids = dict(db.execute(select(Account.code, Account.id).where(Account.company_id == cid)).all())
    created = []
    for ln in lines:
        if ln.code not in ids:  # validation allows this only when the user chose to create accounts
            arabic = any("\u0600" <= ch <= "\u06ff" for ch in ln.name)
            account = Account(
                id=uuid.uuid4(), company_id=cid, code=ln.code, source_batch_id=batch.id,
                name_ar=ln.name if arabic else None, name_en=None if arabic else ln.name,
            )  # fmt: skip
            db.add(account)
            ids[ln.code] = account.id
            created.append(ln.code)
    balance = TrialBalance(
        id=uuid.uuid4(), company_id=cid, period_id=period.id, batch_id=batch.id,
        movement_scope=batch.movement_scope, currency=scope.company.base_currency,
    )  # fmt: skip
    db.add(balance)
    db.flush()
    row_ids = {r.row_no: r.id for r in rows}
    blank = (None, None)
    db.execute(
        insert(TrialBalanceLine),
        [
            {
                "id": uuid.uuid4(), "company_id": cid, "trial_balance_id": balance.id, "account_id": ids[ln.code],
                "source_row_id": row_ids[ln.row_no], "source_name": clean_text(ln.name) or None,
                "opening_debit": (ln.opening or blank)[0], "opening_credit": (ln.opening or blank)[1],
                "movement_debit": (ln.movement or blank)[0], "movement_credit": (ln.movement or blank)[1],
                "closing_debit": ln.closing[0], "closing_credit": ln.closing[1], "closing_derived": ln.closing_derived,
            }
            for ln in lines
        ],
    )  # fmt: skip
    if created:
        audit.record(
            db, request, "account.create_from_import", "import", batch.id, user_id=scope.user.id, company_id=cid,
            after={"codes": created},
        )  # fmt: skip
