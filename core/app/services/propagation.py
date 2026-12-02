"""P3 — propagation de la durée de confidentialité X (section 7.2 de le brief initial).

Règles :
- X(actif) = max des `confidentiality_years` des services qu'il supporte, directement
  (`service_assets`) ou transitivement : si A dépend de B, B hérite des services de A.
- X(flux) = max(X source, X cible, X du service du flux).
- Les actifs archivés ne portent ni ne transmettent de durée.

Calcul à la demande (toujours à jour) par une CTE récursive PostgreSQL. L'union *sans doublons*
de paires (actif, service) garantit la terminaison même en présence de cycles : l'ensemble des
paires possibles est fini et une paire déjà atteinte n'est pas ajoutée deux fois.
"""

import uuid
from collections import deque
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Asset, BusinessService, Dependency, Flow, ServiceAsset


def asset_x_years(db: Session, org_id: uuid.UUID) -> dict[uuid.UUID, int]:
    """{asset_id: X} pour les actifs qui supportent au moins un service (direct ou hérité)."""
    seed = (
        select(ServiceAsset.asset_id.label("asset_id"), ServiceAsset.service_id.label("service_id"))
        .join(Asset, Asset.id == ServiceAsset.asset_id)
        .where(ServiceAsset.org_id == org_id, Asset.archived.is_(False))
    )
    reach = seed.cte("reach", recursive=True)
    target = Asset.__table__.alias("target_asset")
    step = (
        select(Dependency.target_asset_id, reach.c.service_id)
        .join(reach, Dependency.source_asset_id == reach.c.asset_id)
        .join(target, target.c.id == Dependency.target_asset_id)
        .where(Dependency.org_id == org_id, target.c.archived.is_(False))
    )
    reach = reach.union(step)  # UNION (et non UNION ALL) : arrêt garanti sur les cycles
    stmt = (
        select(reach.c.asset_id, func.max(BusinessService.confidentiality_years))
        .join(BusinessService, BusinessService.id == reach.c.service_id)
        .where(BusinessService.org_id == org_id)
        .group_by(reach.c.asset_id)
    )
    return {asset_id: years for asset_id, years in db.execute(stmt)}


def _max(*values: int | None) -> int | None:
    present = [v for v in values if v is not None]
    return max(present) if present else None


def flow_x_years(
    db: Session, org_id: uuid.UUID, assets_x: dict[uuid.UUID, int] | None = None
) -> dict[uuid.UUID, int | None]:
    """{flow_id: X} = max(X source, X cible, X du service du flux)."""
    if assets_x is None:
        assets_x = asset_x_years(db, org_id)
    service_years = dict(
        db.execute(
            select(BusinessService.id, BusinessService.confidentiality_years).where(
                BusinessService.org_id == org_id
            )
        ).all()
    )
    rows = db.execute(
        select(Flow.id, Flow.source_asset_id, Flow.target_asset_id, Flow.service_id).where(
            Flow.org_id == org_id
        )
    )
    return {
        flow_id: _max(
            assets_x.get(source),
            assets_x.get(target),
            service_years.get(service_id) if service_id else None,
        )
        for flow_id, source, target, service_id in rows
    }


# --- Explication : d'où vient le X d'un actif ? ----------------------------------


@dataclass
class PathStep:
    asset_id: uuid.UUID
    name: str


@dataclass
class Contribution:
    service_id: uuid.UUID
    service_name: str
    confidentiality_years: int
    direct: bool
    # Chaîne de dépendances : actif lié au service → … → actif expliqué.
    path: list[PathStep] = field(default_factory=list)


@dataclass
class Explanation:
    asset_id: uuid.UUID
    x_years: int | None
    contributions: list[Contribution]


def explain_asset(db: Session, asset: Asset) -> Explanation:
    """Services qui imposent leur durée à l'actif, avec le plus court chemin de dépendances."""
    org_id = asset.org_id
    active = {
        a.id: a.name
        for a in db.scalars(select(Asset).where(Asset.org_id == org_id, Asset.archived.is_(False)))
    }
    if asset.id not in active:
        return Explanation(asset_id=asset.id, x_years=None, contributions=[])

    # Qui dépend de moi ? (arêtes inversées : cible → sources)
    dependents: dict[uuid.UUID, list[uuid.UUID]] = {}
    for source, target in db.execute(
        select(Dependency.source_asset_id, Dependency.target_asset_id).where(
            Dependency.org_id == org_id
        )
    ):
        if source in active and target in active:
            dependents.setdefault(target, []).append(source)

    services_of: dict[uuid.UUID, list[BusinessService]] = {}
    for link, service in db.execute(
        select(ServiceAsset, BusinessService)
        .join(BusinessService, BusinessService.id == ServiceAsset.service_id)
        .where(ServiceAsset.org_id == org_id)
    ):
        services_of.setdefault(link.asset_id, []).append(service)

    # Parcours en largeur : le premier chemin trouvé vers un service est le plus court.
    paths: dict[uuid.UUID, list[uuid.UUID]] = {asset.id: [asset.id]}
    queue = deque([asset.id])
    contributions: dict[uuid.UUID, Contribution] = {}
    while queue:
        node = queue.popleft()
        for service in services_of.get(node, []):
            if service.id not in contributions:
                chain = list(reversed(paths[node]))
                contributions[service.id] = Contribution(
                    service_id=service.id,
                    service_name=service.name,
                    confidentiality_years=service.confidentiality_years,
                    direct=node == asset.id,
                    path=[PathStep(asset_id=a, name=active[a]) for a in chain],
                )
        for parent in dependents.get(node, []):
            if parent not in paths:  # déjà visité : on ignore (cycles)
                paths[parent] = [*paths[node], parent]
                queue.append(parent)

    ordered = sorted(
        contributions.values(), key=lambda c: (-c.confidentiality_years, c.service_name)
    )
    return Explanation(
        asset_id=asset.id,
        x_years=ordered[0].confidentiality_years if ordered else None,
        contributions=ordered,
    )
