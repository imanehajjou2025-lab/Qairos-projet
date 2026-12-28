"""Ouverture et suivi des dossiers d'étude.

Cloisonnement : rien ici ne relâche la règle « un jeton = une organisation ». La consultante ouvre
un dossier en recevant un jeton du compte qui lui est réservé dans cette organisation."""

import re
import secrets
import unicodedata
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.errors import conflict
from app.models import (
    Asset,
    BusinessService,
    ControlAssessment,
    Dependency,
    Evidence,
    Flow,
    LedgerBlock,
    Observation,
    Organization,
    QuantumAssessment,
    Remediation,
    ReportArchive,
    Risk,
    Role,
    RoleDefinition,
    Scope,
    StudyDossier,
    User,
    UserRole,
)
from app.security import hash_password

# Le compte de la consultante couvre la conduite de l'étude ; les validations qui exigent une
# seconde personne (scan, vérification d'une correction) restent aux comptes de l'entreprise.
MEMBER_EXTRA_ROLES = (Role.RSSI, Role.ANALYST)


def unique_slug(db: Session, name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:50] or "entreprise"
    slug, n = base, 1
    while db.scalar(select(Organization.id).where(Organization.slug == slug)) is not None:
        n += 1
        slug = f"{base}-{n}"
    return slug


def create(
    db: Session,
    owner: User,
    *,
    name: str,
    sector: str | None,
    contact: str | None,
    objective: str | None,
) -> StudyDossier:
    slug = unique_slug(db, name)
    org = Organization(name=name.strip(), slug=slug, sector=sector, country="MA")
    db.add(org)
    db.flush()  # les rôles système de l'organisation sont créés à l'insertion
    member = _member(db, owner, org)
    dossier = StudyDossier(
        org_id=org.id,
        owner_user_id=owner.id,
        member_user_id=member.id,
        contact=contact,
        objective=objective,
    )
    db.add(dossier)
    db.flush()
    return dossier


def _member(db: Session, owner: User, org: Organization) -> User:
    """Le compte réservé à ``owner`` dans l'organisation, créé une seule fois."""
    local, domain = owner.email.split("@", 1)
    email = f"{local}+{org.slug}@{domain}"
    member = db.scalar(select(User).where(User.email == email, User.org_id == org.id))
    if member is not None:
        return member
    member = User(
        org_id=org.id,
        email=email,
        full_name=owner.full_name,
        role=Role.ADMIN,
        # Ce compte ne s'ouvre que depuis le compte de son titulaire.
        password_hash=hash_password(secrets.token_urlsafe(48)),
        is_active=True,
    )
    db.add(member)
    db.flush()
    roles = db.scalars(
        select(RoleDefinition.id).where(
            RoleDefinition.org_id == org.id,
            RoleDefinition.code.in_([r.value for r in MEMBER_EXTRA_ROLES]),
        )
    )
    for role_id in roles:
        db.add(UserRole(org_id=org.id, user_id=member.id, role_id=role_id))
    return member


def grant_access(db: Session, owner: User, source: StudyDossier) -> StudyDossier:
    """Accès de l'administration principale à un dossier tenu par une entreprise."""
    mine = db.scalar(
        select(StudyDossier).where(
            StudyDossier.org_id == source.org_id, StudyDossier.owner_user_id == owner.id
        )
    )
    if mine is not None:
        return mine
    org = db.get(Organization, source.org_id)
    assert org is not None  # noqa: S101 - clé étrangère
    mine = StudyDossier(
        org_id=org.id,
        owner_user_id=owner.id,
        member_user_id=_member(db, owner, org).id,
        title=source.title,
        contact=source.contact,
        objective=source.objective,
    )
    db.add(mine)
    db.flush()
    return mine


def delete_empty(db: Session, dossier: StudyDossier) -> None:
    """Retire un dossier vide chez tous ses titulaires, avec son organisation.

    Un dossier qui contient un travail, ou l'organisation d'une entreprise cliente, est refusé :
    ses preuves et ses rapports ne doivent pas disparaître."""
    org_id = dossier.org_id
    mine = select(StudyDossier.member_user_id).where(StudyDossier.org_id == org_id)
    client = select(StudyDossier.id).join(User, User.id == StudyDossier.owner_user_id)
    used = any(
        db.scalar(select(model.id).where(model.org_id == org_id).limit(1)) is not None
        for model in (Asset, BusinessService, Scope, Observation, Evidence, Risk)
    ) or (db.scalar(select(User.id).where(User.org_id == org_id, User.id.not_in(mine))) is not None)
    used = used or db.scalar(client.where(User.org_id == org_id).limit(1)) is not None
    if used:
        raise conflict("Seul un dossier vide peut être supprimé. Marquez-le « remis ».")
    db.execute(delete(Organization).where(Organization.id == org_id))


def adopt(db: Session, owner: User, *, name: str, objective: str | None) -> StudyDossier:
    """Range les données déjà saisies dans l'organisation du compte sous un dossier d'étude."""
    org = db.get(Organization, owner.org_id)
    assert org is not None  # noqa: S101 - clé étrangère
    dossier = StudyDossier(
        org_id=org.id,
        owner_user_id=owner.id,
        member_user_id=owner.id,
        title=name,
        objective=objective,
    )
    db.add(dossier)
    db.flush()
    return dossier


def is_member_account(db: Session, user_id: uuid.UUID) -> bool:
    return (
        db.scalar(select(StudyDossier.id).where(StudyDossier.member_user_id == user_id)) is not None
    )


def steps(db: Session, org_id: uuid.UUID) -> list[dict[str, object]]:
    """Avancement calculé à partir des données réelles : rien n'est coché à la main."""

    def count(model, *extra) -> int:  # type: ignore[no-untyped-def]
        stmt = select(func.count()).select_from(model).where(model.org_id == org_id, *extra)
        return int(db.scalar(stmt) or 0)

    members = select(StudyDossier.member_user_id).where(StudyDossier.org_id == org_id)
    rows = [
        ("team", "Équipe de l’entreprise", "/users",
         count(User, User.role != Role.AI_SERVICE, User.id.not_in(members))),
        ("assets", "Inventaire des actifs", "/assets", count(Asset)),
        ("services", "Services métier et durée de secret", "/services", count(BusinessService)),
        ("map", "Cartographie des liens", "/map", count(Dependency) + count(Flow)),
        ("scope", "Périmètre autorisé", "/crypto", count(Scope)),
        ("collect", "Scans et rapports d’outils", "/imports", count(Observation)),
        ("quantum", "Échéances quantiques", "/quantum", count(QuantumAssessment)),
        ("risks", "Analyse des risques", "/risks", count(Risk)),
        ("compliance", "Évaluation de la conformité", "/compliance", count(ControlAssessment)),
        ("actions", "Actions correctives", "/q-control", count(Remediation)),
        ("ledger", "Preuves scellées", "/ledger", count(LedgerBlock)),
        ("report", "Rapport final", "/reporting", count(ReportArchive)),
    ]
    return [{"key": k, "label": label, "path": p, "count": n} for k, label, p, n in rows]
