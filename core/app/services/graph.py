"""Construction du graphe de cartographie (nœuds + arêtes) pour une organisation.

`x_years` : durée de confidentialité propagée (P3). `quantum` : couleur de l'horloge
quantique (« unknown » tant qu'aucune évaluation n'a eu lieu).
"""

import uuid
from collections import deque
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Asset, BusinessService, Dependency, Flow, ServiceAsset, Zone
from app.schemas.assets import Graph, GraphEdge, GraphNode
from app.services.propagation import asset_x_years, flow_x_years
from app.services.quantum import quantum_colors

QUANTUM_UNKNOWN = "unknown"  # couleur neutre tant que l'horloge n'a pas tourné


def _service_scope(
    service_id: uuid.UUID, links: list[ServiceAsset], deps: list[Dependency]
) -> set[uuid.UUID]:
    """Actifs du service + tout ce dont ils dépendent (transitivement)."""
    scope = {link.asset_id for link in links if link.service_id == service_id}
    targets: dict[uuid.UUID, list[uuid.UUID]] = {}
    for dep in deps:
        targets.setdefault(dep.source_asset_id, []).append(dep.target_asset_id)
    queue = deque(scope)
    while queue:
        for target in targets.get(queue.popleft(), []):
            if target not in scope:  # les cycles s'arrêtent ici
                scope.add(target)
                queue.append(target)
    return scope


_SEVERITY = {"late": 3, "urgent": 2, "planned": 1, "not_applicable": 0}


def _flow_quantum(colors: dict, flow: Flow) -> Any:
    """Un flux prend l'état le plus grave de ses deux extrémités."""
    ends = [colors[e] for e in (flow.source_asset_id, flow.target_asset_id) if e in colors]
    if not ends:
        return QUANTUM_UNKNOWN
    return max(ends, key=lambda c: _SEVERITY[c["state"]])


def build_graph(db: Session, org_id: uuid.UUID, service_id: uuid.UUID | None = None) -> Graph:
    assets = {
        a.id: a
        for a in db.scalars(select(Asset).where(Asset.org_id == org_id, Asset.archived.is_(False)))
    }
    services = list(db.scalars(select(BusinessService).where(BusinessService.org_id == org_id)))
    zones = list(db.scalars(select(Zone).where(Zone.org_id == org_id)))
    links = [
        link
        for link in db.scalars(select(ServiceAsset).where(ServiceAsset.org_id == org_id))
        if link.asset_id in assets
    ]
    deps = [
        d
        for d in db.scalars(select(Dependency).where(Dependency.org_id == org_id))
        if d.source_asset_id in assets and d.target_asset_id in assets
    ]
    flows = [
        f
        for f in db.scalars(select(Flow).where(Flow.org_id == org_id))
        if f.source_asset_id in assets and f.target_asset_id in assets
    ]

    if service_id is not None:
        scope = _service_scope(service_id, links, deps)
        assets = {k: v for k, v in assets.items() if k in scope}
        services = [s for s in services if s.id == service_id]
        links = [lk for lk in links if lk.service_id == service_id and lk.asset_id in scope]
        deps = [d for d in deps if d.source_asset_id in scope and d.target_asset_id in scope]
        flows = [
            f
            for f in flows
            if f.service_id == service_id
            or (f.source_asset_id in scope and f.target_asset_id in scope)
        ]
        # Un flux du service peut sortir du périmètre : on ajoute ses extrémités.
        for f in flows:
            for end in (f.source_asset_id, f.target_asset_id):
                if end not in assets:
                    asset = db.get(Asset, end)
                    if asset is not None and asset.org_id == org_id and not asset.archived:
                        assets[end] = asset
        used_zones = {a.zone_id for a in assets.values()}
        zones = [z for z in zones if z.id in used_zones]

    assets_x = asset_x_years(db, org_id)
    flows_x = flow_x_years(db, org_id, assets_x)
    colors = quantum_colors(db, org_id)

    nodes: list[GraphNode] = [
        GraphNode(
            id=z.id,
            kind="zone",
            label=z.name,
            data={"trust_level": z.trust_level},
        )
        for z in zones
    ]
    nodes += [
        GraphNode(
            id=s.id,
            kind="service",
            label=s.name,
            data={
                "dgssi_level": s.dgssi_level,
                "confidentiality_years": s.confidentiality_years,
            },
        )
        for s in services
    ]
    nodes += [
        GraphNode(
            id=a.id,
            kind="asset",
            label=a.name,
            data={
                "type": a.type.value,
                "hostname": a.hostname,
                "ip": None if a.ip is None else str(a.ip),
                "fqdn": a.fqdn,
                "criticality": a.criticality,
                "dgssi_level": a.dgssi_level,
                "internet_exposed": a.internet_exposed,
                "zone_id": None if a.zone_id is None else str(a.zone_id),
                "x_years": assets_x.get(a.id),
                "quantum": colors.get(a.id, QUANTUM_UNKNOWN),
            },
        )
        for a in sorted(assets.values(), key=lambda a: a.name)
    ]

    edges: list[GraphEdge] = [
        GraphEdge(id=f"supports:{lk.id}", kind="supports", source=lk.asset_id, target=lk.service_id)
        for lk in links
    ]
    edges += [
        GraphEdge(
            id=f"dependency:{d.id}",
            kind="dependency",
            source=d.source_asset_id,
            target=d.target_asset_id,
            data={"kind": d.kind},
        )
        for d in deps
    ]
    edges += [
        GraphEdge(
            id=f"flow:{f.id}",
            kind="flow",
            source=f.source_asset_id,
            target=f.target_asset_id,
            data={
                "protocol": f.protocol,
                "port": f.port,
                "service_id": None if f.service_id is None else str(f.service_id),
                "x_years": flows_x.get(f.id),
                "quantum": _flow_quantum(colors, f),
            },
        )
        for f in flows
    ]
    return Graph(nodes=nodes, edges=edges)
