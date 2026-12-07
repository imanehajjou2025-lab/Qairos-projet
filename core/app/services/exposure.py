"""Vues de collecte (3A) : exposition, logiciels, candidats (shadow IT), chemins, simulation."""

import ipaddress
import uuid
from collections import defaultdict, deque
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Asset,
    BusinessService,
    Dependency,
    Flow,
    MatchType,
    Observation,
    ObservationMatch,
    ObservationStatus,
    ObservationType,
    ServiceAsset,
)


def _confirmed_assets(db: Session, org_id: uuid.UUID) -> dict[uuid.UUID, uuid.UUID]:
    rows = db.execute(
        select(ObservationMatch.observation_id, ObservationMatch.asset_id).where(
            ObservationMatch.org_id == org_id, ObservationMatch.match_type == MatchType.CONFIRMED
        )
    )
    return {obs: asset for obs, asset in rows}


def _observations(db: Session, org_id: uuid.UUID, kind: ObservationType) -> list[Observation]:
    return list(
        db.scalars(
            select(Observation)
            .where(
                Observation.org_id == org_id,
                Observation.type == kind,
                Observation.status == ObservationStatus.OPEN,
            )
            .order_by(Observation.target, Observation.port, Observation.identifier)
        )
    )


def exposed_services(
    db: Session, org_id: uuid.UUID, asset_id: uuid.UUID | None = None
) -> list[dict[str, Any]]:
    matched = _confirmed_assets(db, org_id)
    names = {a.id: a.name for a in db.scalars(select(Asset).where(Asset.org_id == org_id))}
    out = []
    for obs in _observations(db, org_id, ObservationType.EXPOSURE):
        aid = matched.get(obs.id)
        if asset_id is not None and aid != asset_id:
            continue
        info = obs.normalized or {}
        out.append(
            {
                "observation_id": obs.id,
                "asset_id": aid,
                "asset_name": names.get(aid) if aid else None,
                "target": obs.target,
                "port": obs.port,
                "protocol": info.get("protocol"),
                "service": info.get("service"),
                "product": info.get("product"),
                "version": info.get("version"),
                "first_seen": obs.first_seen,
                "last_seen": obs.last_seen,
                "declared": aid is not None,
            }
        )
    return out


def software_inventory(
    db: Session, org_id: uuid.UUID, asset_id: uuid.UUID | None = None
) -> list[dict[str, Any]]:
    matched = _confirmed_assets(db, org_id)
    names = {a.id: a.name for a in db.scalars(select(Asset).where(Asset.org_id == org_id))}
    seen: dict[tuple, dict[str, Any]] = {}
    for obs in _observations(db, org_id, ObservationType.SOFTWARE):
        aid = matched.get(obs.id)
        if asset_id is not None and aid != asset_id:
            continue
        info = obs.normalized or {}
        key = (aid or obs.target, info.get("product"), info.get("version"))
        row = seen.setdefault(
            key,
            {
                "asset_id": aid,
                "asset_name": names.get(aid) if aid else None,
                "target": obs.target,
                "product": info.get("product") or obs.identifier,
                "version": info.get("version"),
                "cpe": info.get("cpe") or [],
                "evidence": info.get("evidence"),
                "sources": set(),
                "last_seen": obs.last_seen,
            },
        )
        row["sources"].add(obs.source_tool)
        row["last_seen"] = max(row["last_seen"], obs.last_seen)
    for row in seen.values():
        row["sources"] = sorted(row["sources"])
    return list(seen.values())


def candidates(db: Session, org_id: uuid.UUID) -> list[dict[str, Any]]:
    """Cibles vues par les outils sans actif déclaré correspondant (shadow IT potentiel)."""
    matched_ids = set(_confirmed_assets(db, org_id))
    groups: dict[str, dict[str, Any]] = {}
    for obs in db.scalars(select(Observation).where(Observation.org_id == org_id)):
        if obs.id in matched_ids:
            continue
        g = groups.setdefault(
            obs.target,
            {"target": obs.target, "observations": 0, "types": set(), "ports": set(),
             "sources": set(), "last_seen": obs.last_seen},
        )  # fmt: skip
        g["observations"] += 1
        g["types"].add(obs.type.value)
        g["sources"].add(obs.source_tool)
        if obs.port:
            g["ports"].add(obs.port)
        g["last_seen"] = max(g["last_seen"], obs.last_seen)
    out = []
    for g in groups.values():
        try:
            ipaddress.ip_address(g["target"])
            kind = "ip"
        except ValueError:
            kind = "hostname"
        out.append(
            {
                **g,
                "target_kind": kind,
                "types": sorted(g["types"]),
                "ports": sorted(g["ports"]),
                "sources": sorted(g["sources"]),
            }  # fmt: skip
        )
    return sorted(out, key=lambda g: (-g["observations"], g["target"]))


# --- Chemins et simulation ----------------------------------------------------------


def _adjacency(db: Session, org_id: uuid.UUID) -> dict[uuid.UUID, set[uuid.UUID]]:
    """Arêtes orientées « source atteint / dépend de target » (dépendances + flux)."""
    adj: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for dep in db.scalars(select(Dependency).where(Dependency.org_id == org_id)):
        adj[dep.source_asset_id].add(dep.target_asset_id)
    for flow in db.scalars(select(Flow).where(Flow.org_id == org_id)):
        adj[flow.source_asset_id].add(flow.target_asset_id)
    return adj


def find_paths(
    db: Session,
    org_id: uuid.UUID,
    source: uuid.UUID,
    target: uuid.UUID,
    max_depth: int = 6,
    limit: int = 10,
) -> list[list[uuid.UUID]]:
    """Chemins simples du plus court au plus long (borne de profondeur et de nombre)."""
    adj = _adjacency(db, org_id)
    found: list[list[uuid.UUID]] = []
    queue: deque[list[uuid.UUID]] = deque([[source]])
    while queue and len(found) < limit:
        path = queue.popleft()
        if path[-1] == target and len(path) > 1:
            found.append(path)
            continue
        if len(path) > max_depth:
            continue
        for nxt in sorted(adj.get(path[-1], ()), key=str):
            if nxt not in path:
                queue.append([*path, nxt])
    return found


def what_if_isolate(db: Session, org_id: uuid.UUID, isolated: set[uuid.UUID]) -> dict[str, Any]:
    """Que se passe-t-il si ces actifs sont isolés ? Tout actif qui en dépend (directement ou
    non) est impacté ; on en déduit les services métier touchés."""
    reverse: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for src, targets in _adjacency(db, org_id).items():
        for tgt in targets:
            reverse[tgt].add(src)
    impacted: set[uuid.UUID] = set()
    queue = deque(isolated)
    while queue:
        for dependant in reverse.get(queue.popleft(), ()):
            if dependant not in isolated and dependant not in impacted:
                impacted.add(dependant)
                queue.append(dependant)
    affected = isolated | impacted
    services = []
    for svc in db.scalars(select(BusinessService).where(BusinessService.org_id == org_id)):
        linked = set(
            db.scalars(select(ServiceAsset.asset_id).where(ServiceAsset.service_id == svc.id))
        )
        hit = linked & affected
        if hit:
            services.append(
                {
                    "service_id": svc.id,
                    "name": svc.name,
                    "dgssi_level": svc.dgssi_level,
                    "assets_hit": len(hit),
                    "assets_total": len(linked),
                    "fully_cut": linked <= isolated,
                }  # fmt: skip
            )
    return {"isolated": sorted(isolated, key=str), "impacted_assets": sorted(impacted, key=str),
            "services": sorted(services, key=lambda s: (-s["dgssi_level"], s["name"]))}  # fmt: skip
