"""Anti-hallucination : seules les références présentes dans le contexte envoyé sont conservées."""

from typing import Any


def filter_refs(
    refs: list[dict[str, Any]], allowed: set[tuple[str, str]]
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    """(références valides, références rejetées). Une référence est valide si (type, id) figure
    dans l'ensemble autorisé, construit par le Core à partir de l'organisation de l'appelant."""
    kept: list[dict[str, str]] = []
    rejected: list[dict[str, Any]] = []
    for ref in refs:
        key = (str(ref.get("type", "")), str(ref.get("id", "")))
        if key in allowed:
            kept.append({"type": key[0], "id": key[1]})
        else:
            rejected.append(ref)
    return kept, rejected
