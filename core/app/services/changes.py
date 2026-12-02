"""Application de modifications partielles avec calcul du diff (historique, journal)."""

import enum
import ipaddress
import uuid
from typing import Any

from pydantic import BaseModel
from sqlalchemy import inspect


def _jsonable(value: Any) -> Any:
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, uuid.UUID | ipaddress.IPv4Address | ipaddress.IPv6Address):
        return str(value)
    return value


def snapshot(obj: Any, exclude: frozenset[str] = frozenset()) -> dict[str, Any]:
    """Valeurs des colonnes d'un objet SQLAlchemy, sérialisables en JSON."""
    skip = {"id", "org_id", "created_at", "updated_at"} | exclude
    return {
        attr.key: _jsonable(getattr(obj, attr.key))
        for attr in inspect(obj).mapper.column_attrs
        if attr.key not in skip
    }


def apply_changes(obj: Any, body: BaseModel) -> dict[str, dict[str, Any]]:
    """Applique les champs envoyés (exclude_unset) et renvoie {champ: {before, after}}."""
    diff: dict[str, dict[str, Any]] = {}
    for field, new in body.model_dump(exclude_unset=True).items():
        old = getattr(obj, field)
        if _jsonable(old) != _jsonable(new):
            diff[field] = {"before": _jsonable(old), "after": _jsonable(new)}
            setattr(obj, field, new)
    return diff
