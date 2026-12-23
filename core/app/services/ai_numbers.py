"""Contrôle des nombres : une réponse de l'IA ne doit contenir que des nombres présents dans les données.

L'IA n'a le droit ni de calculer ni d'inventer : tout chiffre de 2 positions ou plus (ou à virgule) qui ne
figure pas dans les données fournies est signalé. Conversions tolérées : proportion ↔ pourcentage
(0,82 ↔ 82 %), arrondis à l'entier ou au dixième, composants d'une date. Les nombres d'un seul chiffre
(« 3 mesures », « 2 actifs ») ne sont pas contrôlés : ils servent surtout à compter ou à énumérer.
"""

import json
import re
from typing import Any

_NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?")


def _floats(text: str) -> list[float]:
    out = []
    for token in _NUMBER.findall(text):
        try:
            out.append(float(token.replace(",", ".")))
        except ValueError:  # pragma: no cover - le motif garantit un nombre
            continue
    return out


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= max(0.051, abs(b) * 0.006)


def allowed_values(*sources: Any) -> list[float]:
    """Nombres des sources, plus leur forme en pourcentage et leurs arrondis."""
    values: set[float] = set()
    for src in sources:
        text = src if isinstance(src, str) else json.dumps(src, ensure_ascii=False, default=str)
        for v in _floats(text):
            values.update({v, round(v), round(v, 1), v * 100, round(v * 100), round(v * 100, 1)})
            if v >= 100:
                values.add(v / 100)
    return sorted(values)


def unsupported(answer_texts: list[str], *sources: Any) -> list[str]:
    """Nombres de la réponse absents des sources (dans leur écriture d'origine, sans doublon)."""
    allowed = allowed_values(*sources)
    found: dict[str, None] = {}
    for text in answer_texts:
        for token in _NUMBER.findall(text):
            value = float(token.replace(",", "."))
            if len(token.replace(",", "").replace(".", "")) < 2 and value < 10:
                continue
            if not any(_close(value, a) for a in allowed):
                found[token] = None
    return list(found)
