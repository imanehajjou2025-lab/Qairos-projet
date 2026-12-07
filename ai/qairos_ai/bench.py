"""Banc de mesure réel : `python -m qairos_ai.bench --model qwen2.5:7b --out resultat.json`.

Mesure, sur la machine courante et à travers le vrai pipeline (garde-fous, schéma contraint) :
chargement à froid, préremplissage (jetons/s), génération (jetons/s), latence au premier jeton,
durée totale, mémoire système et mémoire du modèle (Ollama /api/ps).
"""

import argparse
import asyncio
import ctypes
import json
import platform
import time
import uuid
from typing import Any

import httpx

from qairos_ai.config import Settings
from qairos_ai.pipeline import Pipeline
from qairos_ai.providers.ollama import OllamaProvider
from qairos_ai.quota import MemoryQuotaStore


def system_memory_mb() -> dict[str, int]:
    if platform.system() != "Windows":
        return {}

    class MemStatus(ctypes.Structure):
        _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("tot", ctypes.c_ulonglong),
                    ("avail", ctypes.c_ulonglong), ("tpf", ctypes.c_ulonglong), ("apf", ctypes.c_ulonglong),
                    ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]  # fmt: skip

    st = MemStatus()
    st.l = ctypes.sizeof(MemStatus)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))  # type: ignore[attr-defined]
    return {"total_mb": st.tot // 2**20, "available_mb": st.avail // 2**20}


def bundle(n_entities: int, question: str) -> dict[str, Any]:
    ents: list[dict[str, Any]] = [{
        "type": "asset", "id": "asset-1",
        "data": {"name": "VPN-SIEGE", "type": "network", "criticality": 4, "dgssi_level": 4,
                 "internet_exposed": True, "x_years": 25}}]  # fmt: skip
    for i in range(n_entities - 1):
        ents.append({"type": "technical_finding", "id": f"finding-{i}", "data": {
            "cve_id": f"CVE-2024-{1000 + i}", "product": "openssh", "priority_score": 90 - i,
            "applicability": "applicable", "reliability": 0.9,
            "untrusted": {"reason": "Version vulnérable détectée par Trivy sur le port 22 ; correctif disponible."}}})  # fmt: skip
    return {
        "request_id": str(uuid.uuid4()), "organization_id": "org-bench", "user_id": "user-bench",
        "user_role": "rssi", "language": "fr", "task": "analyze_asset", "question": question,
        "context": {"entities": ents, "documents": [], "engine_results": [
            {"name": "criticality_score", "entity": {"type": "asset", "id": "asset-1"}, "value": 0.82,
             "factors": {"exposure": 0.3, "x_years": 0.25}},
            {"name": "q_clock_deadline", "entity": {"type": "asset", "id": "asset-1"}, "value": "2029-06-01"}]},
    }  # fmt: skip


async def one(pipe: Pipeline, label: str, b: dict[str, Any]) -> dict[str, Any]:
    async def alive() -> bool:
        return False

    t0 = time.monotonic()
    row: dict[str, Any] = {"scenario": label}
    try:
        res = await pipe.run_to_result("analyze", b, alive)
        att = res["meta"]["attempts"][-1]
        pt, ot = res["meta"]["usage"]["prompt_tokens"], res["meta"]["usage"]["output_tokens"]
        row.update(ok=True, prompt_tokens=pt, output_tokens=ot, attempts=len(res["meta"]["attempts"]),
                   load_ms=round(att.get("load", 0)), prefill_ms=round(att.get("prompt_eval", 0)),
                   prefill_tok_s=round(pt / (att["prompt_eval"] / 1000), 1) if att.get("prompt_eval") else None,
                   gen_ms=round(att.get("eval", 0)), gen_tok_s=round(ot / (att["eval"] / 1000), 2) if att.get("eval") else None,
                   first_token_ms=round(att.get("first_token_ms") or 0), confidence=res["confidence"],
                   recommendations=len(res["recommendations"]), context_trimmed=res["meta"]["context_trimmed"])  # fmt: skip
    except Exception as exc:  # noqa: BLE001 - le banc consigne l'échec au lieu de s'arrêter
        row.update(
            ok=False, error=getattr(exc, "code", exc.__class__.__name__), message=str(exc)[:200]
        )
    row["total_s"] = round(time.monotonic() - t0, 1)
    return row


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5:7b")
    ap.add_argument("--out", default="bench.json")
    ap.add_argument("--max-output", type=int, default=1024)
    ap.add_argument("--ctx", type=int, default=4096)
    ap.add_argument("--think", default="unset")
    args = ap.parse_args()
    s = Settings(_env_file=None, ai_model=args.model, ai_num_ctx=args.ctx, ai_max_output_tokens=args.max_output,
                 ai_request_timeout_seconds=900, ai_stream_idle_timeout_seconds=600,
                 ai_quota_backend="memory", environment="test", ai_think=args.think)  # fmt: skip
    provider = OllamaProvider(s)
    pipe = Pipeline(s, provider, MemoryQuotaStore())
    out: dict[str, Any] = {"model": args.model, "num_ctx": args.ctx, "max_output_tokens": args.max_output,
                           "machine": platform.processor(), "mem_before": system_memory_mb(), "runs": []}  # fmt: skip
    async with httpx.AsyncClient(
        base_url=s.ollama_url, timeout=60
    ) as c:  # décharge le modèle : mesure à froid
        await c.post("/api/generate", json={"model": args.model, "keep_alive": 0})
        await asyncio.sleep(2)
    out["mem_unloaded"] = system_memory_mb()
    q = "Pourquoi cet actif est-il critique et que faut-il corriger en priorité ?"
    for label, n in [
        ("froid-petit", 2),
        ("chaud-petit", 2),
        ("chaud-moyen", 6),
        ("chaud-grand", 14),
    ]:
        out["runs"].append(await one(pipe, label, bundle(n, q)))
        print(json.dumps(out["runs"][-1], ensure_ascii=False), flush=True)
    async with httpx.AsyncClient(base_url=s.ollama_url, timeout=10) as c:
        out["ollama_loaded"] = (await c.get("/api/ps")).json().get("models", [])
    out["mem_loaded"] = system_memory_mb()
    await provider.aclose()
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    asyncio.run(main())
