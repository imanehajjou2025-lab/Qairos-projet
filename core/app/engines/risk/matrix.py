"""Niveau de risque = vraisemblance × impact (échelles 1–5), classé en bandes configurables."""

from typing import Any

DEFAULT_LIKELIHOOD_LABELS = [
    "très improbable",
    "improbable",
    "possible",
    "probable",
    "quasi certain",
]
DEFAULT_IMPACT_LABELS = ["négligeable", "limité", "important", "grave", "critique"]
DEFAULT_BANDS: list[dict[str, Any]] = [
    {"max": 4, "label": "faible"},
    {"max": 9, "label": "moyen"},
    {"max": 16, "label": "élevé"},
    {"max": 25, "label": "critique"},
]


class MethodError(ValueError):
    pass


def level_of(likelihood: int, impact: int) -> int:
    if not (1 <= likelihood <= 5 and 1 <= impact <= 5):
        raise MethodError("Vraisemblance et impact doivent être entre 1 et 5")
    return likelihood * impact


def validate_bands(bands: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Bandes croissantes, la dernière couvrant le maximum possible (25)."""
    if not 2 <= len(bands) <= 6:
        raise MethodError("Entre 2 et 6 bandes sont attendues")
    previous = 0
    for band in bands:
        limit, label = band.get("max"), str(band.get("label", "")).strip()
        if not isinstance(limit, int) or limit <= previous or not label:
            raise MethodError("Les bandes doivent avoir un libellé et des seuils croissants")
        previous = limit
    if previous != 25:
        raise MethodError("La dernière bande doit se terminer à 25 (risque maximal)")
    return [{"max": b["max"], "label": str(b["label"]).strip()} for b in bands]


def band_for(level: int, bands: list[dict[str, Any]]) -> str:
    for band in bands:
        if level <= band["max"]:
            return str(band["label"])
    return str(bands[-1]["label"])
