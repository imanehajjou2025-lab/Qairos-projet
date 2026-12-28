"""Administration de la plateforme : les entreprises clientes et leurs comptes.

Réservé à l'administrateur principal. Il voit les comptes et peut ouvrir un dossier d'entreprise ;
chaque ouverture passe par un compte à son nom et reste inscrite au journal de l'entreprise."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import select

from app.api.studies import open_session_for, remove_dossier
from app.deps import CurrentUser, DbSession, client_ip
from app.errors import conflict, forbidden, not_found
from app.models import Organization, Role, StudyDossier, User
from app.schemas.org import TokenResponse
from app.security import PASSWORD_MIN_LENGTH, hash_password
from app.services import audit, sessions, studies

router = APIRouter(prefix="/platform", tags=["administration de la plateforme"])


def require_platform_admin(user: CurrentUser) -> User:
    if not user.is_platform_admin:
        raise forbidden()
    return user


PlatformAdmin = Annotated[User, Depends(require_platform_admin)]


class EnterpriseIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    sector: str | None = Field(default=None, max_length=100)
    admin_name: str = Field(min_length=2, max_length=200)
    admin_email: EmailStr
    admin_password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=256)

    @field_validator("admin_email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.strip().lower()


class EnterpriseUpdate(BaseModel):
    active: bool


class DossierIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    contact: str | None = Field(default=None, max_length=200)
    objective: str | None = Field(default=None, max_length=2000)


class AccountOut(BaseModel):
    full_name: str
    email: str
    role: str
    active: bool
    last_login_at: datetime | None


class CaseOut(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime
    done: int
    total: int
    status: str
    accounts: list[AccountOut]


class EnterpriseOut(BaseModel):
    id: uuid.UUID
    name: str
    sector: str | None
    admin: AccountOut
    accounts: list[AccountOut]
    cases: list[CaseOut]


def _account(u: User) -> AccountOut:
    return AccountOut(
        full_name=u.full_name,
        email=u.email,
        role=u.role.value,
        active=u.is_active,
        last_login_at=u.last_login_at,
    )


def _admins(db: DbSession) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .where(User.is_consultant.is_(True), User.is_platform_admin.is_(False))
            .order_by(User.created_at.desc())
        )
    )


def _enterprise(db: DbSession, admin: User) -> EnterpriseOut:
    org = db.get(Organization, admin.org_id)
    assert org is not None  # noqa: S101 - clé étrangère
    members = set(db.scalars(select(StudyDossier.member_user_id)))
    cases = []
    case_orgs: set[uuid.UUID] = set()
    for d in db.scalars(select(StudyDossier).where(StudyDossier.owner_user_id == admin.id)):
        case_org = db.get(Organization, d.org_id)
        assert case_org is not None  # noqa: S101 - clé étrangère
        case_orgs.add(d.org_id)
        team = db.scalars(select(User).where(User.org_id == d.org_id).order_by(User.full_name))
        steps = studies.steps(db, d.org_id)
        cases.append(
            CaseOut(
                id=d.id,
                created_at=d.created_at,
                done=sum(1 for x in steps if x["count"]),
                total=len(steps),
                name=d.title or case_org.name,
                status=d.status,
                accounts=[_account(u) for u in team if u.id not in members],
            )
        )
    own = db.scalars(select(User).where(User.org_id == org.id).order_by(User.full_name))
    return EnterpriseOut(
        id=org.id,
        name=org.name,
        sector=org.sector,
        admin=_account(admin),
        # Les comptes d'un dossier repris sont déjà listés sous ce dossier.
        accounts=[] if org.id in case_orgs else [_account(u) for u in own if u.id != admin.id],
        cases=cases,
    )


@router.get("/enterprises", response_model=list[EnterpriseOut])
def list_enterprises(db: DbSession, _: PlatformAdmin) -> list[EnterpriseOut]:
    return [_enterprise(db, a) for a in _admins(db)]


@router.post("/enterprises", response_model=EnterpriseOut, status_code=status.HTTP_201_CREATED)
def create_enterprise(
    body: EnterpriseIn, request: Request, db: DbSession, me: PlatformAdmin
) -> EnterpriseOut:
    if db.scalar(select(User.id).where(User.email == body.admin_email)) is not None:
        raise conflict("Un compte utilise déjà cette adresse e-mail")
    org = Organization(
        name=body.name.strip(),
        slug=studies.unique_slug(db, body.name),
        sector=body.sector,
        country="MA",
    )
    db.add(org)
    db.flush()
    admin = User(
        org_id=org.id,
        email=body.admin_email,
        full_name=body.admin_name.strip(),
        role=Role.ADMIN,
        password_hash=hash_password(body.admin_password),
        is_active=True,
        is_consultant=True,
    )
    db.add(admin)
    db.flush()
    audit.record(
        db,
        org_id=me.org_id,
        user_id=me.id,
        action="platform.enterprise_created",
        entity_type="organization",
        entity_id=org.id,
        payload={"name": org.name},
        ip=client_ip(request),
    )
    db.commit()
    return _enterprise(db, admin)


@router.patch("/enterprises/{enterprise_id}", response_model=EnterpriseOut)
def update_enterprise(
    enterprise_id: uuid.UUID,
    body: EnterpriseUpdate,
    request: Request,
    db: DbSession,
    me: PlatformAdmin,
) -> EnterpriseOut:
    admin = next((a for a in _admins(db) if a.org_id == enterprise_id), None)
    if admin is None:
        raise not_found()
    # Suspendre une entreprise coupe aussi les accès ouverts dans ses dossiers.
    member_ids = db.scalars(
        select(StudyDossier.member_user_id).where(StudyDossier.owner_user_id == admin.id)
    )
    accounts = [admin, *(db.get(User, i) for i in member_ids)]
    for account in accounts:
        assert account is not None  # noqa: S101 - clé étrangère
        account.is_active = body.active
        if not body.active:
            sessions.revoke_all(db, account.id, account.org_id, me.id)
    audit.record(
        db,
        org_id=me.org_id,
        user_id=me.id,
        action="platform.enterprise_status",
        entity_type="organization",
        entity_id=enterprise_id,
        payload={"active": body.active},
        ip=client_ip(request),
    )
    db.commit()
    return _enterprise(db, admin)


@router.post(
    "/enterprises/{enterprise_id}/dossiers",
    response_model=EnterpriseOut,
    status_code=status.HTTP_201_CREATED,
)
def create_dossier(
    enterprise_id: uuid.UUID,
    body: DossierIn,
    request: Request,
    db: DbSession,
    me: PlatformAdmin,
) -> EnterpriseOut:
    """Un dossier de plus pour cette entreprise, tenu par son administrateur."""
    admin = next((a for a in _admins(db) if a.org_id == enterprise_id), None)
    if admin is None:
        raise not_found()
    if not admin.is_active:
        raise conflict("L’accès de cette entreprise est suspendu")
    org = db.get(Organization, admin.org_id)
    assert org is not None  # noqa: S101 - clé étrangère
    dossier = studies.create(db, admin, sector=org.sector, **body.model_dump())
    audit.record(
        db,
        org_id=me.org_id,
        user_id=me.id,
        action="platform.dossier_created",
        entity_type="study_dossier",
        entity_id=dossier.id,
        payload={"name": body.name},
        ip=client_ip(request),
    )
    db.commit()
    return _enterprise(db, admin)


@router.delete("/dossiers/{study_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dossier(
    study_id: uuid.UUID,
    request: Request,
    db: DbSession,
    me: PlatformAdmin,
) -> None:
    d = db.get(StudyDossier, study_id)
    if d is None:
        raise not_found()
    remove_dossier(db, request, d, me)


@router.post("/dossiers/{study_id}/open", response_model=TokenResponse)
def open_dossier(
    study_id: uuid.UUID, request: Request, db: DbSession, me: PlatformAdmin
) -> TokenResponse:
    source = db.get(StudyDossier, study_id)
    if source is None:
        raise not_found()
    mine = studies.grant_access(db, me, source)
    audit.record(
        db,
        org_id=mine.org_id,
        user_id=mine.member_user_id,
        action="platform.dossier_opened",
        entity_type="study_dossier",
        entity_id=source.id,
        payload={"platform_admin": me.email},
        ip=client_ip(request),
    )
    return open_session_for(db, request, mine)
