"""Charge du service IA : plusieurs instances partageant un même Valkey.

Vérifie (1) la cohérence des quotas entre instances sous concurrence, (2) l'isolation entre
organisations, (3) le débit et la latence (fournisseur simulé : mesure le service, pas le modèle).
"""
import argparse, asyncio, statistics, sys, time, uuid
import httpx


def bundle(org, user):
    return {"request_id": str(uuid.uuid4()), "organization_id": org, "user_id": user, "user_role": "rssi",
            "language": "fr", "task": "analyze_asset", "question": "Pourquoi cet actif est-il critique ?",
            "context": {"entities": [{"type": "asset", "id": "a-1", "data": {"name": "WEB01"}}],
                        "engine_results": [], "documents": []}}


async def call(client, url, org, user, sem, out):
    async with sem:
        t = time.perf_counter()
        try:
            r = await client.post(f"{url}/v1/analyze", json=bundle(org, user))
            out.append((r.status_code, time.perf_counter() - t, r.json().get("error", {}).get("code") if r.status_code != 200 else None))
        except Exception as e:  # noqa: BLE001
            out.append((0, time.perf_counter() - t, type(e).__name__))


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--urls", nargs="+", required=True)
    ap.add_argument("--token", required=True)
    ap.add_argument("--user-limit", type=int, default=30)
    a = ap.parse_args()
    fails = []
    async with httpx.AsyncClient(headers={"Authorization": f"Bearer {a.token}"}, timeout=120) as c:
        # 1. quota par utilisateur, réparti sur toutes les instances, concurrence 12
        org, user, out = str(uuid.uuid4()), str(uuid.uuid4()), []
        n = a.user_limit + 20
        sem = asyncio.Semaphore(12)
        await asyncio.gather(*(call(c, a.urls[i % len(a.urls)], org, user, sem, out) for i in range(n)))
        ok = sum(1 for s, *_ in out if s == 200); q = sum(1 for s, _, code in out if s == 429 and code == "quota_exceeded")
        other = [x for x in out if x[0] not in (200, 429)]
        print(f"[quota partagé] {n} requêtes sur {len(a.urls)} instance(s) : {ok} acceptées, {q} refusées (429), autres={other[:3]}")
        if ok != a.user_limit or q != n - a.user_limit or other:
            fails.append("quota inter-instances")
        # 2. un autre utilisateur de la même org n'est pas bloqué par le quota individuel
        out2 = []
        await call(c, a.urls[0], org, str(uuid.uuid4()), asyncio.Semaphore(1), out2)
        print("[isolation par utilisateur]", out2[0][0])
        if out2[0][0] != 200:
            fails.append("isolation utilisateur")
        # 3. débit : 300 requêtes, 100 organisations, concurrence 24
        out3, sem = [], asyncio.Semaphore(24)
        orgs = [(str(uuid.uuid4()), str(uuid.uuid4())) for _ in range(100)]
        t0 = time.perf_counter()
        await asyncio.gather(*(call(c, a.urls[i % len(a.urls)], *orgs[i % 100], sem, out3) for i in range(300)))
        dt = time.perf_counter() - t0
        lat = sorted(l for s, l, _ in out3 if s == 200)
        codes = {}
        for s, _, code in out3:
            codes[(s, code)] = codes.get((s, code), 0) + 1
        print(f"[débit] 300 requêtes en {dt:.1f}s = {300/dt:.1f} req/s ; p50={statistics.median(lat)*1000:.0f} ms "
              f"p95={lat[int(len(lat)*.95)-1]*1000:.0f} ms ; codes={codes}")
        if any(s not in (200, 503) for s, *_ in out3):
            fails.append("erreurs inattendues sous charge")
    print("ECHECS :", fails or "aucun")
    return 1 if fails else 0

sys.exit(asyncio.run(main()))
