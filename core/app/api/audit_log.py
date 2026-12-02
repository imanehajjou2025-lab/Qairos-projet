import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.deps import DbSession, require_roles
from app.models import AuditLog, Role, User
from app.schemas.org import AuditLogOut

router = APIRouter(prefix="/audit-log", tags=["journal d'audit"])


@router.get("", response_model=list[AuditLogOut])
def list_audit_log(
    db: DbSession,
    user: User = Depends(require_roles(Role.ADMIN, Role.RSSI, Role.AUDITOR)),
    action: str | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[AuditLog]:
    stmt = select(AuditLog).where(AuditLog.org_id == user.org_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    stmt = stmt.order_by(AuditLog.created_at.desc(), AuditLog.id).limit(limit).offset(offset)
    return list(db.scalars(stmt))
