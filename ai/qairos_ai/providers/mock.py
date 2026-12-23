"""Fournisseur simulé (tests, démonstration sans modèle) : déterministe, avec modes de panne.

Il lit le bloc de données du prompt (comme le ferait un vrai modèle) et produit une sortie conforme
au schéma. Les modes reproduisent les défaillances réelles : JSON invalide, sortie tronquée,
lenteur, silence, panne.
"""

import asyncio
import hashlib
import json
import math
import re
import unicodedata
from collections.abc import AsyncIterator, Callable
from datetime import date, timedelta
from typing import Any

from qairos_ai.errors import model_unavailable
from qairos_ai.providers.base import Delta, Final, GenRequest, ProviderHealth

MODES = {
    "ok",
    "invalid_json",
    "wrong_schema",
    "truncated",
    "slow",
    "hang",
    "stall",
    "error",
    "bad_algo",
}
_DATA = re.compile(r"<<<DATA-(?P<n>[0-9a-f]+)\n(?P<d>.*?)\nDATA-(?P=n)>>>", re.DOTALL)


_WORD = re.compile(r"[a-z0-9]{3,}")


def hash_embedding(text: str, dim: int) -> list[float]:
    """Embedding déterministe pour les tests : sac de mots (accents ôtés, radical de 5 lettres) haché
    sur `dim` dimensions, puis normalisé. Deux textes qui partagent des mots sont proches ; des textes
    sans mot commun sont orthogonaux. Ce n'est PAS un modèle sémantique."""
    folded = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    vec = [0.0] * dim
    for word in _WORD.findall(folded):
        h = int.from_bytes(hashlib.blake2b(word[:5].encode(), digest_size=8).digest(), "big")
        vec[h % dim] += 1.0 if (h >> 63) & 1 else -1.0
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec] if norm else vec


class MockProvider:
    name = "mock"

    def __init__(
        self,
        model: str = "mock-1",
        mode: str = "ok",
        chunk_size: int = 24,
        delay: float = 0.0,
        script: Callable[[GenRequest, int], str | None] | None = None,
    ) -> None:
        if mode not in MODES:
            raise ValueError(f"mode mock inconnu : {mode}")
        self.model, self.mode, self.chunk_size, self.delay, self.script = (
            model,
            mode,
            chunk_size,
            delay,
            script,
        )
        self.embed_dim = 1024
        self.embed_calls: list[list[str]] = []
        self.calls: list[GenRequest] = []
        self.active = 0  # flux ouverts : doit revenir à 0 après annulation / délai
        self.closed_streams = 0

    # -- production du texte ------------------------------------------------------------------
    def _data(self, request: GenRequest) -> dict[str, Any]:
        m = _DATA.search(request.messages[-1].content if request.messages else "")
        for msg in reversed(request.messages):
            m = _DATA.search(msg.content)
            if m:
                break
        return json.loads(m.group("d")) if m else {}

    def _answer(self, request: GenRequest) -> dict[str, Any]:
        data = self._data(request)
        ents = data.get("context", {}).get("entities", [])
        wants_plan = request.json_schema is not None and "steps" in json.dumps(request.json_schema)
        if wants_plan:
            return self._plan(data)
        if data.get("task") == "ask-knowledge":
            return self._knowledge(data)
        return {
            "answer": f"Analyse simulée de {len(ents)} objet(s) du contexte.",
            "recommendations": [{
                "title": "Examiner les éléments à plus forte priorité", "priority": "high",
                "rationale": "Les scores proviennent des moteurs du Core.",
                "refs": [{"type": e["type"], "id": e["id"]} for e in ents[:2]],
                "assumptions": ["Contexte fourni complet."]}],
            "citations": [], "missing_info": [], "confidence": "medium",
            "limits": "Réponse simulée : aucune analyse réelle.",
        }  # fmt: skip

    def _knowledge(self, data: dict[str, Any]) -> dict[str, Any]:
        docs = data.get("context", {}).get("documents", [])
        if not docs:
            return {"answer": "Cette information n'est pas disponible dans la base de connaissances.",
                    "citations": [], "missing_info": ["Aucun extrait pertinent."], "confidence": "low"}  # fmt: skip
        d = docs[0]
        quote = " ".join(str(d.get("excerpt", "")).split()[:12])
        return {
            "answer": f"D'après « {d.get('title', '')} » : {quote}",
            "citations": [{"doc_id": d["doc_id"], "title": d.get("title", ""), "page": d.get("page"),
                           "excerpt": quote}],
            "missing_info": [], "confidence": "medium",
        }  # fmt: skip

    def _plan(self, data: dict[str, Any]) -> dict[str, Any]:
        ctx = data.get("context", {})
        today = date.today()
        qa = {
            e["data"].get("asset_id"): e
            for e in ctx.get("entities", [])
            if e["type"] == "quantum_assessment"
        }
        steps = []
        for n, a in enumerate(
            [e for e in ctx.get("entities", []) if e["type"] == "asset"], start=1
        ):
            q = qa.get(a["id"], {}).get("data", {})
            dl = date.fromisoformat(q["deadline_date"]) if q.get("deadline_date") else None
            steps.append({
                "order": n, "asset_id": a["id"], "action": f"Migrer {a['data'].get('name', a['id'])}",
                "target_algorithm": "RSA-4096" if self.mode == "bad_algo" else "X25519MLKEM768",
                "depends_on": [], "planned_start": today.isoformat(),
                "planned_end": ((dl - timedelta(days=30)) if dl else today + timedelta(days=180)).isoformat(),
                "rationale": "Étape simulée.", "refs": [],
            })  # fmt: skip
        return {"steps": steps, "missing_info": [], "confidence": "medium"}

    def _text(self, request: GenRequest, attempt: int) -> str:
        if self.script is not None and (scripted := self.script(request, attempt)) is not None:
            return scripted
        if self.mode == "invalid_json":
            return '{"answer": "début de réponse sans fin'
        if self.mode == "wrong_schema":
            return json.dumps({"nope": True})
        return json.dumps(self._answer(request), ensure_ascii=False)

    # -- interface ------------------------------------------------------------------------------
    async def stream(self, request: GenRequest) -> AsyncIterator[Delta | Final]:
        self.calls.append(request)
        attempt = len(self.calls)
        if self.mode == "error":
            raise model_unavailable()
        self.active += 1
        try:
            if self.mode == "hang":
                await asyncio.sleep(3600)
            text = self._text(request, attempt)
            if self.mode == "truncated":
                text = text[: max(10, len(text) // 2)]
            for i in range(0, len(text), self.chunk_size):
                if self.delay or self.mode == "slow":
                    await asyncio.sleep(self.delay or 0.2)
                else:
                    await asyncio.sleep(0)
                yield Delta(text[i : i + self.chunk_size])
                if (
                    self.mode == "stall"
                ):  # un premier jeton puis silence : teste le délai d'inactivité
                    await asyncio.sleep(3600)
            n = max(1, len(text) // 3)
            yield Final(
                "length" if self.mode == "truncated" else "stop",
                prompt_tokens=sum(len(m.content) for m in request.messages) // 3,
                output_tokens=n,
            )
        finally:
            self.active -= 1
            self.closed_streams += 1

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if self.mode == "error":
            raise model_unavailable()
        self.embed_calls.append(list(texts))
        return [hash_embedding(t, self.embed_dim) for t in texts]

    async def health(self) -> ProviderHealth:
        return ProviderHealth(self.mode != "error", self.model, True, "simulé")

    async def aclose(self) -> None:
        return None
