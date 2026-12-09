"""Exercice RÉEL du service IA : 2 processus uvicorn simultanés partageant Valkey (créneau + quotas), puis arrêt
brutal d'Ollama pendant une génération et reprise. Nécessite Ollama local, Valkey (VALKEY_URL), le venv core.
Usage : python scripts/e2e_ai_resilience.py [--model qwen2.5:1.5b] [--valkey redis://localhost:6479/9] [--kill-ollama]
Le mode --kill-ollama arrête le processus Ollama (puis le relance) : à n'utiliser que machine libre."""
import argparse, json, os, subprocess, sys, threading, time, uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
PY = ROOT / "core" / ".venv" / "Scripts" / "python.exe"
TOKEN = "e2e-" + uuid.uuid4().hex
PREFIX = f"e2e:{uuid.uuid4().hex[:6]}"  # commun aux deux processus : c'est ce qui prouve le partage


def start(port: int, a, extra: dict[str, str]) -> subprocess.Popen:
    env = {**os.environ, "AI_PROVIDER": "ollama", "AI_MODEL": a.model, "AI_SERVICE_TOKEN": TOKEN, "VALKEY_URL": a.valkey,
           "AI_QUOTA_PREFIX": PREFIX, "AI_QUOTA_BACKEND": "valkey", "ENVIRONMENT": "dev", **extra}
    return subprocess.Popen([str(PY), "-m", "uvicorn", "qairos_ai.app:app_factory", "--factory", "--port", str(port), "--log-level", "warning"],
                            cwd=ROOT / "ai", env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait(port: int) -> None:
    for _ in range(60):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/health", timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            time.sleep(1)
    raise SystemExit(f"processus :{port} non démarré")


def body(org: str, user: str) -> dict:
    return {"request_id": str(uuid.uuid4()), "organization_id": org, "user_id": user, "user_role": "rssi", "language": "fr",
            "task": "analyze_asset", "question": "Pourquoi VPN-SIEGE est-il critique ?",
            "context": {"entities": [{"type": "asset", "id": "asset-1", "data": {"name": "VPN-SIEGE", "criticality": 4}}],
                        "documents": [], "engine_results": []}}


def post(port: int, org="org-e2e", user="u1", timeout=900) -> tuple[int, dict]:
    try:
        r = httpx.post(f"http://127.0.0.1:{port}/v1/analyze", json=body(org, user), headers={"Authorization": f"Bearer {TOKEN}"}, timeout=timeout)
        return r.status_code, (r.json() if r.headers.get("content-type", "").startswith("application/json") else {})
    except httpx.HTTPError as exc:
        return 0, {"error": type(exc).__name__}


def concurrent(a) -> bool:
    print("== 2 processus réels, 1 créneau partagé (Valkey)")
    p1, p2 = start(8211, a, {"AI_MAX_CONCURRENT_GENERATIONS": "1", "AI_QUEUE_WAIT_SECONDS": "3"}), None
    try:
        p2 = start(8212, a, {"AI_MAX_CONCURRENT_GENERATIONS": "1", "AI_QUEUE_WAIT_SECONDS": "3"})
        wait(8211); wait(8212)
        res: dict[str, tuple[int, dict]] = {}
        t1 = threading.Thread(target=lambda: res.__setitem__("p1", post(8211, user="a")))
        t1.start(); time.sleep(4)
        res["p2"] = post(8212, user="b", timeout=60)
        t1.join()
        print("   P1 (génère) :", res["p1"][0], "| P2 (concurrent) :", res["p2"][0], res["p2"][1].get("code", ""))
        return res["p1"][0] == 200 and res["p2"][0] == 503
    finally:
        for p in (p1, p2):
            if p: p.terminate()


def quotas(a) -> bool:
    print("== quota partagé entre 2 processus (2 requêtes/heure/utilisateur)")
    ex = {"AI_QUOTA_REQUESTS_PER_HOUR_USER": "2", "AI_QUEUE_WAIT_SECONDS": "3", "AI_MAX_OUTPUT_TOKENS": "64"}
    p1, p2 = start(8213, a, ex), start(8214, a, ex)
    try:
        wait(8213); wait(8214)
        codes = [post(8213, user="q")[0], post(8214, user="q")[0], post(8213, user="q")[0], post(8214, user="q")[0]]
        print("   codes :", codes, "(les 2 premiers consomment le quota, les suivants → 429 quel que soit le processus)")
        return codes[2] == 429 and codes[3] == 429 and 429 not in codes[:2]
    finally:
        p1.terminate(); p2.terminate()


def kill_ollama(a) -> bool:
    print("== arrêt brutal d'Ollama pendant la génération, puis reprise")
    p = start(8215, a, {"AI_QUEUE_WAIT_SECONDS": "3"})
    try:
        wait(8215)
        res: dict[str, tuple[int, dict]] = {}
        t = threading.Thread(target=lambda: res.__setitem__("r", post(8215, user="k")))
        t.start(); time.sleep(8)
        subprocess.run(["taskkill", "/F", "/IM", "ollama.exe"], capture_output=True, check=False)
        subprocess.run(["taskkill", "/F", "/IM", "ollama app.exe"], capture_output=True, check=False)
        t0 = time.time(); t.join(timeout=300)
        print(f"   génération interrompue : code {res['r'][0]} {res['r'][1].get('code', '')} (après {time.time() - t0:.0f} s)")
        h = httpx.get("http://127.0.0.1:8215/health", timeout=10).json()
        print("   /health pendant la panne :", {k: h.get(k) for k in ("status", "provider_reachable", "model_available") if k in h})
        slot_free = post(8215, user="k2", timeout=60)
        print("   requête pendant la panne :", slot_free[0], slot_free[1].get("code", ""), "(attendu : erreur claire, pas de blocage du créneau)")
        subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                if httpx.get("http://localhost:11434/api/tags", timeout=2).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(1)
        again = post(8215, user="k3")
        print("   après redémarrage d'Ollama :", again[0])
        return res["r"][0] != 200 and slot_free[0] in (502, 503) and again[0] == 200
    finally:
        p.terminate()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5:1.5b")
    ap.add_argument("--valkey", default="redis://localhost:6479/9")
    ap.add_argument("--kill-ollama", action="store_true")
    a = ap.parse_args()
    results = {"concurrence": concurrent(a), "quotas": quotas(a)}
    if a.kill_ollama:
        results["ollama_arrete"] = kill_ollama(a)
    print("RÉSULTATS :", results)
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
