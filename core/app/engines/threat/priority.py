"""Priorisation contextuelle d'un constat : gravité, exploitation réelle, exposition, criticité."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Priority:
    score: float  # 0–100
    band: int  # 1 faible · 2 moyen · 3 élevé · 4 critique
    explanation: dict[str, float | bool | str] = field(default_factory=dict)


def prioritize(
    *,
    cvss: float | None,
    epss: float | None,
    in_kev: bool,
    asset_criticality: int | None,
    internet_exposed: bool,
    applicability: str,
) -> Priority:
    """Un constat non applicable ne mobilise personne : score 0. Une exploitation connue (KEV)
    impose la bande critique ; EPSS et exposition Internet remontent la priorité."""
    if applicability == "not_applicable":
        return Priority(0.0, 1, {"raison": "non applicable"})
    parts = {
        "gravite": round((cvss or 0.0) / 10 * 40, 1),
        "epss": round((epss or 0.0) * 20, 1),
        "kev": 25.0 if in_kev else 0.0,
        "criticite_actif": round((asset_criticality or 2) / 4 * 10, 1),
        "exposition_internet": 5.0 if internet_exposed else 0.0,
    }
    score = min(100.0, sum(parts.values()))
    if applicability == "uncertain":
        score = round(score * 0.6, 1)  # à confirmer : pondéré, jamais ignoré
        parts["incertitude"] = 0.6
    band = 4 if score >= 75 else 3 if score >= 50 else 2 if score >= 25 else 1
    if in_kev and applicability == "applicable":
        band = 4
    return Priority(round(score, 1), band, {**parts, "kev_force_critique": in_kev})
