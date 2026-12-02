import uuid

from fastapi import APIRouter, Depends, Request

from app.deps import CurrentOrg, DbSession, client_ip, require_roles
from app.errors import not_found
from app.models import Organization, Role, User
from app.schemas.org import OrganizationOut, OrganizationUpdate
from app.services import audit

router = APIRouter(prefix="/organizations", tags=["organisations"])

# La création d'organisations se fait hors API (commande d'amorçage `python -m app.cli`),
# car aucun rôle de la plateforme ne couvre plusieurs organisations.


@router.get("", response_model=list[OrganizationOut])
def list_organizations(db: DbSession, org_id: CurrentOrg) -> list[Organization]:
    org = db.get(Organization, org_id)
    return [org] if org else []


@router.get("/{organization_id}", response_model=OrganizationOut)
def get_organization(organization_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> Organization:
    if organization_id != org_id:
        raise not_found()
    org = db.get(Organization, org_id)
    if org is None:
        raise not_found()
    return org


@router.patch("/{organization_id}", response_model=OrganizationOut)
def update_organization(
    organization_id: uuid.UUID,
    body: OrganizationUpdate,
    request: Request,
    db: DbSession,
    user: User = Depends(require_roles(Role.ADMIN)),
) -> Organization:
    if organization_id != user.org_id:
        raise not_found()
    org = db.get(Organization, user.org_id)
    if org is None:
        raise not_found()
    before = org.name
    org.name = body.name
    audit.record(
        db,
        org_id=org.id,
        user_id=user.id,
        action="organization.update",
        entity_type="organization",
        entity_id=org.id,
        payload={"name": {"before": before, "after": body.name}},
        ip=client_ip(request),
    )
    db.commit()
    return org
