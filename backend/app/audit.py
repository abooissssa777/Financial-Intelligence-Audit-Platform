import uuid

from fastapi import Request
from sqlalchemy.orm import Session

from .models import AuditLog


def record(
    db: Session,
    request: Request | None,
    action: str,
    entity: str,
    entity_id: object = None,
    *,
    user_id: uuid.UUID | None = None,
    company_id: uuid.UUID | None = None,
    before: dict | None = None,
    after: dict | None = None,
    reason: str | None = None,
) -> None:
    """Add an audit entry to the current transaction, so it is saved only with the change itself."""
    db.add(
        AuditLog(
            user_id=user_id, company_id=company_id, action=action, entity=entity,
            entity_id=None if entity_id is None else str(entity_id),
            before=before, after=after, reason=reason,
            ip=request.client.host if request and request.client else None,
        )  # fmt: skip
    )
