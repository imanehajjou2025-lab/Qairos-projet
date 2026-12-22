"""Référentiels extraits de knowledge_sources : structure, types, absence de texte de norme, chargement Core."""

import json
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import Requirement
from app.services.compliance import load_framework

FW = Path(__file__).resolve().parents[2] / "contracts" / "frameworks"
EXPECTED = {  # code -> (nombre d'entrées, type)
    "iso-27002": (93, "recommendation"), "iso-27001-annexa": (93, "normative"), "iso-27001": (28, "normative"),
    "iso-27005": (22, "recommendation"), "ma-loi-09-08": (67, "regulatory"), "ma-loi-05-20": (53, "regulatory"),
    "ma-decret-2-24-921": (20, "regulatory"),
    "ma-decret-2-21-406": (46, "regulatory"), "ma-decret-2-08-518": (26, "regulatory"),
    "ma-decret-2-09-165": (51, "regulatory"),  # décrets scannés, lus par OCR local
}  # fmt: skip


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_structure_and_no_norm_text(name):
    doc = json.loads((FW / f"{name}.json").read_text(encoding="utf-8"))
    count, rtype = EXPECTED[name]
    reqs = doc["requirements"]
    assert len(reqs) == count and {r["type"] for r in reqs} == {rtype}
    assert len({r["ref"] for r in reqs}) == count
    assert all(len(r["title"]) <= 120 and not r["source_verified"] for r in reqs), "intitulés courts, non vérifiés"
    assert len(doc["source_document_sha256"]) == 64 and "short_text" not in json.dumps(doc)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_loads_in_core(db, name):
    raw = (FW / f"{name}.json").read_bytes()
    fw, n = load_framework(db, raw)
    db.flush()
    assert n == EXPECTED[name][0]
    rows = db.scalars(select(Requirement).where(Requirement.framework_id == fw.id)).all()
    assert {r.type.value for r in rows} == {EXPECTED[name][1]}


def test_ocr_gaps_are_flagged_for_human_check():
    """Un article que l'OCR n'a pas lu est comblé d'après la numérotation, et doit être signalé."""
    flagged = {}
    for name in ("ma-decret-2-21-406", "ma-decret-2-08-518", "ma-decret-2-09-165"):
        doc = json.loads((FW / f"{name}.json").read_text(encoding="utf-8"))
        flagged[name] = sorted(r["ref"] for r in doc["requirements"] if "[à vérifier : OCR]" in r["title"])
    assert flagged == {
        "ma-decret-2-21-406": [],
        "ma-decret-2-08-518": ["D2-08-518/Art.19", "D2-08-518/Art.4"],
        "ma-decret-2-09-165": ["D2-09-165/Art.48"],
    }
