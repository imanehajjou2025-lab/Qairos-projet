"""S1c — extraits de flux OFFICIELS réels (CISA KEV, FIRST/Empirical EPSS, NVD 2.0 récupérés le 2026-12-09).
Complète les tests sur échantillons : le format réel (en-tête EPSS, champs KEV, CPE NVD) est accepté,
la provenance (SHA-256, version) est tracée, un rechargement identique n'ajoute rien, et un flux
compressé (.csv.gz, forme de distribution EPSS) est décompressé par la commande de chargement."""

import gzip
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import select

from app import cli
from app.models import CveRecord, EpssScore, KevEntry
from app.services import threat_feeds as feeds

FIX = Path(__file__).parent / "fixtures" / "real"


def test_real_kev_epss_nvd_load_with_provenance(db):
    kev = (FIX / "kev-official-excerpt.json").read_bytes()
    epss = (FIX / "epss-official-excerpt.csv").read_bytes()
    nvd = (FIX / "nvd-official-excerpt.json").read_bytes()
    assert feeds.load_kev(db, kev, "2026.12.08", "https://www.cisa.gov") == 25
    assert feeds.load_epss(db, epss, "2026-12-08") == 40
    assert feeds.load_nvd(db, nvd, "2026-12-09") == 15
    db.commit()
    assert db.scalar(select(KevEntry).limit(1)).date_added is not None
    score = db.scalar(select(EpssScore).where(EpssScore.cve_id == "CVE-1999-0001"))
    assert 0 < score.score < 1 and score.scored_on is not None
    assert all(c.cvss_score is None or 0 <= c.cvss_score <= 10 for c in db.scalars(select(CveRecord)))
    # même contenu : refusé sans doublon (traçabilité par empreinte)
    assert feeds.load_kev(db, kev, "2026.12.08") == 0


def test_cli_decompresses_gzip_feeds(tmp_path, db):
    raw = (FIX / "epss-official-excerpt.csv").read_bytes()
    f = tmp_path / "epss.csv.gz"
    f.write_bytes(gzip.compress(raw))
    rc = cli._load_reference(SimpleNamespace(kind="epss", file=str(f), version="gz-test", source_url=None))
    assert rc == 0
    assert db.scalar(select(EpssScore).where(EpssScore.cve_id == "CVE-1999-0002")) is not None
