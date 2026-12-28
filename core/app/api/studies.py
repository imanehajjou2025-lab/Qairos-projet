"""Dossiers d'étude : ouvrir l'étude d'une entreprise et la suivre jusqu'au rapport."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.config import get_settings
from app.deps import CurrentUser, DbSession, client_ip
from app.errors import forbidden, not_found
from app.models import Organization, SessionKind, StudyDossier, User
from app.schemas.org import TokenResponse
from app.services import audit, sessions, studies

router = APIRouter(prefix="/studies", tags=["dossiers d'étude"])


def require_consultant(user: CurrentUser) -> User:
    if not user.is_consultant:
        raise forbidden()
    return user


Consultant = Annotated[User, Depends(require_consultant)]


class StudyIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    sector: str | None = Field(default=None, max_length=100)
    contact: str | None = Field(default=None, max_length=200)
    objective: str | None = Field(default=None, max_length=2000)


class StudyUpdate(BaseModel):
    status: Literal["open", "delivered"]


class StudyOut(BaseModel):
    id: uuid.UUID
    name: str
    sector: str | None
    contact: str | None
    objective: str | None
    status: str
    created_at: datetime
    steps: list[dict[str, Any]]


def _out(db: DbSession, d: StudyDossier) -> StudyOut:
    org = db.get(Organization, d.org_id)
    assert org is not None  # noqa: S101 - clé étrangère
    return StudyOut(
        id=d.id,
        name=d.title or org.name,
        sector=org.sector,
        contact=d.contact,
        objective=d.objective,
        status=d.status,
        created_at=d.created_at,
        steps=studies.steps(db, d.org_id),
    )


def _owned(db: DbSession, study_id: uuid.UUID, user: User) -> StudyDossier:
    d = db.get(StudyDossier, study_id)
    if d is None or d.owner_user_id != user.id:
        raise not_found()
    return d


@router.get("", response_model=list[StudyOut])
def list_studies(db: DbSession, user: Consultant) -> list[StudyOut]:
    rows = db.scalars(
        select(StudyDossier)
        .where(StudyDossier.owner_user_id == user.id)
        .order_by(StudyDossier.created_at.desc())
    )
    return [_out(db, d) for d in rows]


@router.get("/current", response_model=StudyOut | None)
def current_study(db: DbSession, user: CurrentUser) -> StudyOut | None:
    """Le dossier de l'organisation connectée, s'il y en a un."""
    d = db.scalar(select(StudyDossier).where(StudyDossier.org_id == user.org_id))
    return _out(db, d) if d else None


@router.post("", response_model=StudyOut, status_code=status.HTTP_201_CREATED)
def create_study(body: StudyIn, request: Request, db: DbSession, user: Consultant) -> StudyOut:
    d = studies.create(db, user, **body.model_dump())
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="study.created",
        entity_type="study_dossier",
        entity_id=d.id,
        payload={"name": body.name},
        ip=client_ip(request),
    )
    db.commit()
    return _out(db, d)


def open_session_for(db: DbSession, request: Request, d: StudyDossier) -> TokenResponse:
    member = db.get(User, d.member_user_id)
    if member is None or not member.is_active:
        raise forbidden("L'accès à ce dossier a été retiré par l'entreprise")
    ttl = get_settings().jwt_expires_minutes * 60
    session, token = sessions.open_session(
        db,
        member,
        kind=SessionKind.LOGIN,
        ttl_seconds=ttl,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    audit.record(
        db,
        org_id=member.org_id,
        user_id=member.id,
        action="study.consultant_opened",
        entity_type="session",
        entity_id=session.id,
        ip=client_ip(request),
    )
    db.commit()
    return TokenResponse(access_token=token, expires_in=ttl)


@router.post("/{study_id}/open", response_model=TokenResponse)
def open_study(
    study_id: uuid.UUID, request: Request, db: DbSession, user: Consultant
) -> TokenResponse:
    return open_session_for(db, request, _owned(db, study_id, user))


@router.delete("/{study_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_study(study_id: uuid.UUID, request: Request, db: DbSession, user: Consultant) -> None:
    remove_dossier(db, request, _owned(db, study_id, user), user)


def remove_dossier(db: DbSession, request: Request, d: StudyDossier, actor: User) -> None:
    org = db.get(Organization, d.org_id)
    assert org is not None  # noqa: S101 - clé étrangère
    name, dossier_id = d.title or org.name, d.id
    studies.delete_empty(db, d)
    audit.record(
        db,
        org_id=actor.org_id,
        user_id=actor.id,
        action="study.deleted",
        entity_type="study_dossier",
        entity_id=dossier_id,
        payload={"name": name},
        ip=client_ip(request),
    )
    db.commit()


@router.patch("/{study_id}", response_model=StudyOut)
def update_study(
    study_id: uuid.UUID, body: StudyUpdate, request: Request, db: DbSession, user: Consultant
) -> StudyOut:
    d = _owned(db, study_id, user)
    d.status = body.status
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="study.status",
        entity_type="study_dossier",
        entity_id=d.id,
        payload={"status": body.status},
        ip=client_ip(request),
    )
    db.commit()
    return _out(db, d)
