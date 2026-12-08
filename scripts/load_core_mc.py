"""Charge Core : N actifs vulnérables, évaluation Q-CLOCK complète (Monte Carlo) chronométrée.
À exécuter dans le conteneur core : docker exec -i <core> python - <org_slug> <N> < scripts/load_core_mc.py"""
import sys, time, uuid
from datetime import UTC, datetime
from sqlalchemy import select
from app.db import get_sessionmaker
from app.models import Asset, AssetType, CryptoAsset, Organization
from app.services.crypto.classify import CryptoUsage, PqcStatus
from app.services.quantum import assess_org

slug, n = sys.argv[1], int(sys.argv[2])
with get_sessionmaker()() as db:
    org = db.scalar(select(Organization).where(Organization.slug == slug))
    now = datetime.now(UTC)
    t = time.perf_counter()
    for i in range(n):
        a = Asset(org_id=org.id, name=f"load-{uuid.uuid4().hex[:8]}", type=AssetType.IT, criticality=1 + i % 4)
        db.add(a); db.flush()
        db.add(CryptoAsset(org_id=org.id, asset_id=a.id, target=f"10.9.{i//250}.{i%250}", port=443, protocol="tls",
                           algorithm="RSA", key_size=2048, usage=CryptoUsage.KEY_EXCHANGE, quantum_vulnerable=True,
                           pqc_status=PqcStatus.VULNERABLE, first_seen=now, last_seen=now))
    db.commit()
    print(f"insertion de {n} actifs : {time.perf_counter()-t:.1f}s")
    t = time.perf_counter()
    res = assess_org(db, org.id)
    db.commit()
    dt = time.perf_counter() - t
    print(f"assess_org : {dt:.1f}s ({dt/max(n,1)*1000:.1f} ms/actif) -> {res}")
