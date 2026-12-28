import uuid
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, undefer

from .. import audit
from ..config import get_settings
from ..db import get_db
from ..engine.lines import line_list
from ..errors import fail
from ..importing import columns, service, templates
from ..models import (
    PARTNER_KINDS,
    Account,
    BatchStatus,
    ImportBatch,
    ImportFile,
    ImportKind,
    ImportRow,
    TrialBalance,
    User,
)
from ..reporting import used_accounts
from ..security import Scope, in_company

router = APIRouter(prefix="/api/companies/{company_id}/imports", tags=["imports"])
Reason = Field(min_length=3, max_length=500)


class MappingIn(BaseModel):
    sheet: str
    header_row: int = Field(ge=1)
    header_rows: int = Field(1, ge=0, le=3)
    mapping: dict[str, int]
    period_id: uuid.UUID | None = None
    movement_scope: Literal["month", "ytd"] | None = None
    create_missing_accounts: bool = False


class CorrectionIn(BaseModel):
    field: str
    value: str = Field(max_length=500)
    reason: str = Reason


class ExcludeIn(BaseModel):
    row_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20_000)
    issue_codes: list[Literal["total_row", "label_row", "summary_account"]] = []
    excluded: bool
    reason: str = Reason


class ChoicesIn(BaseModel):
    choices: dict[Annotated[str, Field(max_length=400)], str | None] = Field(min_length=1, max_length=5000)


class ReasonIn(BaseModel):
    reason: str = Reason


class ApproveIn(BaseModel):
    replace: bool = False
    reason: str | None = Field(None, max_length=500)


def out(db: Session, b: ImportBatch) -> dict:
    ids = {b.created_by, b.submitted_by, b.decided_by} - {None}
    names = dict(db.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all())
    replaces = None
    waiting = b.period_id and b.status in (BatchStatus.draft, BatchStatus.submitted)
    if waiting and b.kind in PARTNER_KINDS:
        current = service.active_partners(db, b.company_id, b.period_id, b.kind)
        replaces = current and current.id
    elif waiting:
        replaces = db.scalar(
            select(TrialBalance.id).where(
                TrialBalance.company_id == b.company_id, TrialBalance.period_id == b.period_id, TrialBalance.is_active
            )
        )
    return {
        "id": b.id, "kind": b.kind, "status": b.status, "filename": b.file.filename, "size": b.file.size,
        "sha256": b.file.sha256, "sheet": b.sheet, "header_row": b.header_row, "header_rows": b.header_rows,
        "mapping": b.mapping, "period_id": b.period_id, "movement_scope": b.movement_scope,
        "create_missing_accounts": b.create_missing_accounts, "summary": b.summary,
        "created_by": names.get(b.created_by), "created_by_id": b.created_by, "created_at": b.created_at,
        "submitted_by": names.get(b.submitted_by), "submitted_by_id": b.submitted_by, "submitted_at": b.submitted_at,
        "decided_by": names.get(b.decided_by), "decided_at": b.decided_at, "decision_note": b.decision_note,
        "replaces": replaces, "bands": b.choices.get("bands"),
    }  # fmt: skip


@router.get("")
def list_imports(s: Scope = Depends(in_company("read_imports")), db: Session = Depends(get_db)):
    q = (
        select(ImportBatch, User.full_name).join(User, User.id == ImportBatch.created_by)
        .options(joinedload(ImportBatch.file), joinedload(ImportBatch.period))
        .where(ImportBatch.company_id == s.company.id).order_by(ImportBatch.created_at.desc()).limit(200)
    )  # fmt: skip
    return [
        {
            "id": b.id, "kind": b.kind, "status": b.status, "filename": b.file.filename, "created_at": b.created_at,
            "created_by": name, "period_end": b.period.end_date if b.period else None,
            "errors": b.summary["errors"] if b.summary else None,
            "warnings": b.summary["warnings"] if b.summary else None,
        }
        for b, name in db.execute(q)
    ]  # fmt: skip


@router.post("", status_code=201)
async def upload(
    request: Request, kind: ImportKind = Form(), file: UploadFile = File(), s: Scope = Depends(in_company("prepare")),
    db: Session = Depends(get_db),
):  # fmt: skip
    limit = get_settings().max_upload_mb
    content = await file.read(limit * 1024 * 1024 + 1)
    if len(content) > limit * 1024 * 1024:
        raise fail(413, "file_too_large", max=limit)

    def work() -> dict:
        batch = service.upload(db, request, s, kind, file.filename or "file", content)
        seen = db.scalar(
            select(func.count()).select_from(ImportFile).where(
                ImportFile.company_id == s.company.id, ImportFile.sha256 == batch.file.sha256, ImportFile.id != batch.file_id
            )
        )  # fmt: skip
        db.commit()
        return out(db, batch) | {"uploaded_before": bool(seen)}

    return await run_in_threadpool(work)


@router.get("/templates/{kind}")
def template(
    kind: ImportKind, lang: Literal["ar", "en"] = "ar", s: Scope = Depends(in_company("prepare")),
    db: Session = Depends(get_db),
):  # fmt: skip
    """An Excel file to fill in and upload through the same import."""
    if kind == ImportKind.chart_of_accounts:
        name, content = templates.chart_of_accounts(lang)
    elif kind == ImportKind.customer_ageing:
        name, content = templates.customer_ageing(lang)
    elif kind in PARTNER_KINDS:
        name, content = templates.partner_balances(lang, kind)
    else:
        accounts = list(db.scalars(select(Account).where(Account.company_id == s.company.id).order_by(Account.code)))
        above = {a.parent_code for a in accounts}
        rows = [
            (a.code, (a.name_ar or a.name_en) if lang == "ar" else (a.name_en or a.name_ar))
            for a in accounts if a.is_active and a.code not in above
        ]  # fmt: skip
        name, content = templates.trial_balance(lang, rows)
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}"},
    )


@router.get("/{batch_id}")
def read(batch_id: uuid.UUID, s: Scope = Depends(in_company("read_imports")), db: Session = Depends(get_db)):
    return out(db, service.get_batch(db, s, batch_id))


@router.get("/{batch_id}/preview")
def preview(
    batch_id: uuid.UUID, s: Scope = Depends(in_company("read_imports")), db: Session = Depends(get_db),
    sheet: str | None = None, header_row: int | None = Query(None, ge=1), header_rows: int = Query(1, ge=0, le=3),
):  # fmt: skip
    """Raw cells of a sheet with a suggested header and column mapping."""
    batch = service.get_batch(db, s, batch_id)
    sheets = service.sheets_of(db, batch)
    chosen = next((x for x in sheets if x.name == sheet), None) if sheet else columns.likely_sheet(batch.kind, sheets)
    if not chosen or (header_row and header_row > len(chosen.rows)):
        raise fail(422, "sheet_or_header_invalid")
    if header_row is None:
        header_row, header_rows = columns.find_header(chosen.rows, batch.kind)
    titles = columns.headers(chosen.rows, header_row, header_rows)
    mapping, ambiguous = columns.suggest(batch.kind, titles, chosen.rows[header_row - 1 + header_rows :])
    return {
        "sheets": [x.name for x in sheets], "sheet": chosen.name, "header_row": header_row, "header_rows": header_rows,
        "columns": titles, "suggested": mapping, "ambiguous": ambiguous, "rows": chosen.rows[: header_row + header_rows + 12],
        "row_count": len(chosen.rows), "fields": service.fields_for(batch.kind),
    }  # fmt: skip


@router.get("/{batch_id}/file")
def download(
    batch_id: uuid.UUID, request: Request, s: Scope = Depends(in_company("read_imports")), db: Session = Depends(get_db)
):
    batch = service.get_batch(db, s, batch_id)
    f = db.scalar(select(ImportFile).options(undefer(ImportFile.content)).where(ImportFile.id == batch.file_id))
    audit.record(
        db, request, "import.download", "import", batch.id, user_id=s.user.id, company_id=s.company.id,
        after={"file": f.filename},
    )  # fmt: skip
    db.commit()
    return Response(
        f.content,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(f.filename, safe='')}",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.put("/{batch_id}/mapping")
def set_mapping(
    batch_id: uuid.UUID, body: MappingIn, request: Request, s: Scope = Depends(in_company("prepare")),
    db: Session = Depends(get_db),
):  # fmt: skip
    batch = service.editable(db, s, batch_id)
    service.apply_mapping(db, request, s, batch, **body.model_dump())
    db.commit()
    return out(db, batch)


def row_out(r: ImportRow, mapping: dict[str, int]) -> dict:
    return {
        "id": r.id, "row_no": r.row_no, "values": service.effective(r, mapping), "corrections": r.corrections,
        "source": {f: r.raw[mapping[f]] for f in r.corrections if f in mapping}, "excluded": r.excluded,
        "exclusion_reason": r.exclusion_reason, "issues": r.issues,
    }  # fmt: skip


@router.get("/{batch_id}/rows")
def rows(
    batch_id: uuid.UUID, s: Scope = Depends(in_company("read_imports")), db: Session = Depends(get_db),
    show: Literal["all", "errors", "warnings", "excluded", "corrected"] = "all",
    offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500),
):  # fmt: skip
    batch = service.get_batch(db, s, batch_id)
    q = select(ImportRow).where(ImportRow.batch_id == batch.id)
    if show == "errors":
        q = q.where(ImportRow.has_error)
    elif show == "warnings":
        q = q.where(ImportRow.issues.contains([{"severity": "warning"}]))
    elif show == "excluded":
        q = q.where(ImportRow.excluded)
    elif show == "corrected":
        q = q.where(ImportRow.corrections != {})
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    page = db.scalars(q.order_by(ImportRow.row_no).offset(offset).limit(limit))
    return {"total": total, "rows": [row_out(r, batch.mapping or {}) for r in page]}


@router.get("/{batch_id}/rows/{row_id}")
def source_row(
    batch_id: uuid.UUID, row_id: uuid.UUID, s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)
):
    """Trace one posted figure back to its cell in the original file."""
    batch = service.get_batch(db, s, batch_id)
    r = db.scalar(select(ImportRow).where(ImportRow.id == row_id, ImportRow.batch_id == batch.id))
    if not r:
        raise fail(404, "not_found")
    return row_out(r, batch.mapping) | {
        "raw": r.raw, "mapping": batch.mapping, "filename": batch.file.filename, "sheet": batch.sheet,
        "sha256": batch.file.sha256,
    }  # fmt: skip


@router.patch("/{batch_id}/rows/{row_id}")
def correct_row(
    batch_id: uuid.UUID, row_id: uuid.UUID, body: CorrectionIn, request: Request,
    s: Scope = Depends(in_company("prepare")), db: Session = Depends(get_db),
):  # fmt: skip
    batch = service.editable(db, s, batch_id, (BatchStatus.draft,))
    service.correct(db, request, s, batch, row_id, body.field, body.value, body.reason)
    db.commit()
    return out(db, batch)


@router.get("/{batch_id}/groups")
def groups(batch_id: uuid.UUID, s: Scope = Depends(in_company("read_imports")), db: Session = Depends(get_db)):
    return service.open_groups(db, s.company, service.get_batch(db, s, batch_id))


@router.get("/{batch_id}/lines")
def statement_lines(batch_id: uuid.UUID, s: Scope = Depends(in_company("read_imports")), db: Session = Depends(get_db)):
    """Where each account of an imported chart would be shown: confirmed, or a suggestion."""
    batch = service.get_batch(db, s, batch_id)
    accounts = service.statement_lines(db, s.company, batch)
    used = used_accounts(db, s.company.id)
    codes = used and set(db.scalars(select(Account.code).where(Account.company_id == s.company.id, Account.id.in_(used))))
    return {
        "lines": line_list(),
        "accounts": [a | {"id": a["code"], "used": codes is None or a["code"] in codes} for a in accounts],
    }


@router.put("/{batch_id}/choices")
def choose(
    batch_id: uuid.UUID, body: ChoicesIn, request: Request, s: Scope = Depends(in_company("prepare")),
    db: Session = Depends(get_db),
):  # fmt: skip
    batch = service.editable(db, s, batch_id, (BatchStatus.draft,))
    service.choose(db, request, s, batch, body.choices)
    db.commit()
    return out(db, batch)


@router.post("/{batch_id}/exclude")
def exclude_rows(
    batch_id: uuid.UUID, body: ExcludeIn, request: Request, s: Scope = Depends(in_company("prepare")),
    db: Session = Depends(get_db),
):  # fmt: skip
    batch = service.editable(db, s, batch_id, (BatchStatus.draft,))
    service.exclude(db, request, s, batch, **body.model_dump())
    db.commit()
    return out(db, batch)


@router.post("/{batch_id}/submit")
def submit(
    batch_id: uuid.UUID, request: Request, s: Scope = Depends(in_company("prepare")), db: Session = Depends(get_db)
):
    batch = service.editable(db, s, batch_id, (BatchStatus.draft,))
    service.submit(db, request, s, batch)
    db.commit()
    return out(db, batch)


@router.post("/{batch_id}/approve")
def approve(
    batch_id: uuid.UUID, body: ApproveIn, request: Request, s: Scope = Depends(in_company("approve")),
    db: Session = Depends(get_db),
):  # fmt: skip
    batch = service.editable(db, s, batch_id, (BatchStatus.submitted,))
    service.approve(db, request, s, batch, replace=body.replace, reason=body.reason)
    db.commit()
    return out(db, batch)


@router.post("/{batch_id}/send-back")
def send_back(
    batch_id: uuid.UUID, body: ReasonIn, request: Request, s: Scope = Depends(in_company("approve")),
    db: Session = Depends(get_db),
):  # fmt: skip
    batch = service.editable(db, s, batch_id, (BatchStatus.submitted,))
    service.send_back(db, request, s, batch, body.reason)
    db.commit()
    return out(db, batch)


@router.post("/{batch_id}/undo", status_code=201)
def undo(
    batch_id: uuid.UUID, body: ReasonIn, request: Request, s: Scope = Depends(in_company("approve")),
    db: Session = Depends(get_db),
):  # fmt: skip
    """Take back the approval of posted balances. Returns the draft that now holds their rows."""
    batch = service.editable(db, s, batch_id, (BatchStatus.posted,))
    draft = service.undo(db, request, s, batch, body.reason)
    db.commit()
    return out(db, draft)


@router.post("/{batch_id}/cancel")
def cancel(
    batch_id: uuid.UUID, body: ReasonIn, request: Request, s: Scope = Depends(in_company("prepare")),
    db: Session = Depends(get_db),
):  # fmt: skip
    batch = service.editable(db, s, batch_id)
    service.cancel(db, request, s, batch, body.reason)
    db.commit()
    return out(db, batch)
