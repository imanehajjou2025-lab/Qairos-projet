"""Une CVE concerne-t-elle ce logiciel dans cette version ?

Verdicts : `applicable` (version dans une plage affectée, preuve fiable), `not_applicable`
(produit absent des produits affectés, ou version hors plage), `uncertain` (version inconnue,
bannière seule, ou CVE sans données de produit) : à confirmer par un humain.
"""

import re
from dataclasses import dataclass
from typing import Any

# Preuves considérées comme fiables pour conclure « applicable ».
RELIABLE = frozenset({"package-manager", "authenticated", "manual"})


@dataclass(frozen=True)
class Verdict:
    applicability: str  # applicable | not_applicable | uncertain
    reason: str


def normalize_product(name: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", "", (name or "").lower())


def parse_version(value: str | None) -> tuple[int, ...] | None:
    """Partie numérique d'une version ; le suffixe de distribution (« -1ubuntu2 ») est ignoré."""
    if not value:
        return None
    text = re.sub(r"^\d+:", "", value.strip().lower().lstrip("v"))  # époque Debian
    text = re.split(r"[-+~_ ]", text, maxsplit=1)[0]
    parts = re.findall(r"\d+", text)
    if not parts or not re.match(r"^\d", text):
        return None
    return tuple(int(p) for p in parts)


def _cmp(a: tuple[int, ...], b: tuple[int, ...]) -> int:
    n = max(len(a), len(b))
    a, b = a + (0,) * (n - len(a)), b + (0,) * (n - len(b))
    return (a > b) - (a < b)


def _in_range(version: tuple[int, ...], entry: dict[str, Any]) -> bool | None:
    """None si la plage est inexploitable (bornes illisibles)."""
    checks = (
        ("start_incl", lambda c: c >= 0),
        ("start_excl", lambda c: c > 0),
        ("end_incl", lambda c: c <= 0),
        ("end_excl", lambda c: c < 0),
        ("exact", lambda c: c == 0),
    )
    for key, ok in checks:
        bound = entry.get(key)
        if not bound:
            continue
        parsed = parse_version(bound)
        if parsed is None:
            return None
        if not ok(_cmp(version, parsed)):
            return False
    return True  # sans borne : toutes les versions du produit


def evaluate(
    product: str | None,
    version: str | None,
    evidence: str | None,
    affected: list[dict[str, Any]],
) -> Verdict:
    if not affected:
        return Verdict("uncertain", "Aucune donnée de produit affecté pour cette CVE")
    wanted = normalize_product(product)
    entries = [e for e in affected if normalize_product(e.get("product")) == wanted and wanted]
    if not entries:
        return Verdict("not_applicable", "Produit absent des produits affectés par cette CVE")
    parsed = parse_version(version)
    if parsed is None:
        return Verdict("uncertain", "Version du logiciel inconnue ou illisible")
    results = [_in_range(parsed, e) for e in entries]
    if any(r is True for r in results):
        if evidence in RELIABLE:
            return Verdict("applicable", f"Version {version} dans une plage affectée")
        return Verdict(
            "uncertain",
            f"Version {version} dans une plage affectée, mais lue sur une bannière "
            "(à confirmer : correctif rétroporté possible)",
        )
    if any(r is None for r in results):
        return Verdict("uncertain", "Plage de versions affectées illisible")
    return Verdict("not_applicable", f"Version {version} hors des plages affectées")
