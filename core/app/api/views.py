"""Construction des réponses enrichies de la durée de confidentialité propagée (P3)."""

import uuid
from collections.abc import Iterable

from sqlalchemy.orm import Session

from app.models import Asset, Flow
from app.schemas.assets import AssetOut, FlowOut
from app.services.propagation import asset_x_years, flow_x_years


def assets_out(db: Session, org_id: uuid.UUID, assets: Iterable[Asset]) -> list[AssetOut]:
    assets = list(assets)  # consommer le résultat avant la requête suivante
    x = asset_x_years(db, org_id)
    return [AssetOut.model_validate(a).model_copy(update={"x_years": x.get(a.id)}) for a in assets]


def asset_out(db: Session, asset: Asset) -> AssetOut:
    return assets_out(db, asset.org_id, [asset])[0]


def flows_out(db: Session, org_id: uuid.UUID, flows: Iterable[Flow]) -> list[FlowOut]:
    flows = list(flows)
    x = flow_x_years(db, org_id)
    return [FlowOut.model_validate(f).model_copy(update={"x_years": x.get(f.id)}) for f in flows]


def flow_out(db: Session, flow: Flow) -> FlowOut:
    return flows_out(db, flow.org_id, [flow])[0]
