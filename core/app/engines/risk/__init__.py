"""Méthode de risque (ISO 27005, échelles paramétrables) — fonctions pures."""

from app.engines.risk.matrix import (
    DEFAULT_BANDS,
    DEFAULT_IMPACT_LABELS,
    DEFAULT_LIKELIHOOD_LABELS,
    MethodError,
    band_for,
    level_of,
    validate_bands,
)

__all__ = [
    "DEFAULT_BANDS",
    "DEFAULT_IMPACT_LABELS",
    "DEFAULT_LIKELIHOOD_LABELS",
    "MethodError",
    "band_for",
    "level_of",
    "validate_bands",
]
