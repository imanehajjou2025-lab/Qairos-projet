"""Service IA simulé (déterministe) conforme à contracts/ai-service.md.

Sert à tester la passerelle du Core sans le prototype ni Ollama. Les « modes » reproduisent les
comportements à risque d'une vraie IA : références inventées, algorithme faible ou classique,
dépassement d'échéance, dépendances circulaires, sortie invalide, indisponibilité.
"""

from datetime import date, timedelta
from typing import Any

MODES = {"ok", "hallucinate", "bad_algo", "weak", "late", "cycle", "mixed", "garbage", "error"}


def _err(status: int, code: str, message: str) -> tuple[int, dict[str, Any]]:
    return status, {"error": {"code": code, "message": message}}


def _entities(payload: dict[str, Any], type_: str) -> list[dict[str, Any]]:
    return [e for e in payload.get("context", {}).get("entities", []) if e["type"] == type_]


def _answer(payload: dict[str, Any], mode: str) -> tuple[int, dict[str, Any]]:
    entities = payload.get("context", {}).get("entities", [])
    refs = [{"type": e["type"], "id": e["id"]} for e in entities[:2]]
    if mode == "hallucinate":
        refs = [*refs, {"type": "asset", "id": "00000000-0000-0000-0000-00000000dead"}]
    question = payload.get("question") or "synthèse"
    return 200, {
        "request_id": payload["request_id"], "model": "mock-1",
        "answer": f"Analyse simulée ({len(entities)} objet(s) du contexte) : {question}",
        "recommendations": [{
            "title": "Examiner les éléments à plus forte priorité",
            "rationale": "Les scores proviennent des moteurs du Core.",
            "priority": "high", "refs": refs, "assumptions": ["Contexte fourni complet."],
        }],
        "citations": [{"doc_id": "doc-inconnu", "title": "Document absent", "excerpt": "…"}],
        "missing_info": ["Propriétaire de l'actif non renseigné."], "confidence": "medium",
        "limits": "Réponse simulée : aucune analyse réelle.",
    }  # fmt: skip


def _plan(payload: dict[str, Any], mode: str) -> tuple[int, dict[str, Any]]:
    today = date.today()
    qa = {e["data"]["asset_id"]: e for e in _entities(payload, "quantum_assessment")}
    steps = []
    for n, asset in enumerate(_entities(payload, "asset"), start=1):
        q = qa.get(asset["id"], {}).get("data", {})
        deadline = date.fromisoformat(q["deadline_date"]) if q.get("deadline_date") else None
        end = (deadline - timedelta(days=30)) if deadline else today + timedelta(days=180)
        algo = {"bad_algo": "RSA-4096", "weak": "ML-KEM-512"}.get(mode, "X25519MLKEM768")
        if mode == "late":
            end = (deadline or today) + timedelta(days=400)
        steps.append({
            "order": n, "asset_id": asset["id"],
            "action": f"Migrer {asset['data']['name']} vers {algo}", "target_algorithm": algo,
            "depends_on": [], "planned_start": today.isoformat(), "planned_end": end.isoformat(),
            "rationale": "Étape simulée.",
            "refs": [{"type": "quantum_assessment", "id": qa[asset["id"]]["id"]}] if asset["id"] in qa else [],
        })  # fmt: skip
    if mode == "mixed" and len(steps) >= 2:  # une étape conforme, une non conforme
        steps[1]["target_algorithm"] = "RSA-4096"
    if mode == "cycle" and len(steps) >= 2:
        steps[0]["depends_on"], steps[1]["depends_on"] = [2], [1]
    if mode == "hallucinate" and steps:
        steps[0]["refs"].append({"type": "asset", "id": "00000000-0000-0000-0000-00000000dead"})
    return 200, {"request_id": payload["request_id"], "model": "mock-1", "steps": steps,
                 "missing_info": [], "confidence": "medium"}  # fmt: skip


def respond(
    path: str, payload: dict[str, Any], authorization: str | None, mode: str = "ok",
    expected_token: str | None = None,
) -> tuple[int, dict[str, Any]]:
    if expected_token is not None and authorization != f"Bearer {expected_token}":
        return _err(401, "internal_error", "Jeton de service invalide.")
    if mode == "error":
        return _err(503, "model_unavailable", "Le modèle local n'est pas joignable.")
    if mode == "garbage":
        return 200, {"nope": True}
    if path == "/v1/migration-plan":
        return _plan(payload, mode)
    if path in ("/v1/analyze", "/v1/chat", "/v1/summary"):
        return _answer(payload, mode)
    return _err(404, "unsupported_task", f"Tâche non prise en charge : {path}")
