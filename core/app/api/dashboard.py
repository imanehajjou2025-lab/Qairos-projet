"""Tableaux de bord par rôle et rapport de synthèse (M14)."""

from typing import Any

from fastapi import APIRouter

from app.deps import CurrentOrg, CurrentUser, DbSession
from app.errors import forbidden, unprocessable
from app.services import dashboard as svc

router = APIRouter(prefix="/dashboard", tags=["Tableaux de bord"])


@router.get("/report")
def summary_report(db: DbSession, org: CurrentOrg, user: CurrentUser) -> dict[str, Any]:
    if user.role.value not in ("admin", "rssi", "executive", "auditor"):
        raise forbidden()
    return svc.report(db, org)


@router.get("/{role}")
def dashboard(role: str, db: DbSession, org: CurrentOrg, user: CurrentUser) -> dict[str, Any]:
    if role not in svc.ROLES:
        raise unprocessable(f"Rôle inconnu : {role} (attendu : {', '.join(svc.ROLES)})")
    if role != user.role.value and user.role.value != "admin":
        raise forbidden()
    return svc.build(db, org, role)
