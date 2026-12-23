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
# Référentiels confrontés aux pages du Bulletin officiel (2026-12-23) ; tous les autres restent à vérifier.
VERIFIED_AGAINST_SOURCE = {"ma-decret-2-21-406", "ma-decret-2-08-518", "ma-decret-2-09-165"}


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_structure_and_no_norm_text(name):
    doc = json.loads((FW / f"{name}.json").read_text(encoding="utf-8"))
    count, rtype = EXPECTED[name]
    reqs = doc["requirements"]
    assert len(reqs) == count and {r["type"] for r in reqs} == {rtype}
    assert len({r["ref"] for r in reqs}) == count
    expected_verified = name in VERIFIED_AGAINST_SOURCE
    assert all(len(r["title"]) <= 120 and r["source_verified"] is expected_verified for r in reqs), name
    assert len(doc["source_document_sha256"]) == 64 and "short_text" not in json.dumps(doc)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_loads_in_core(db, name):
    raw = (FW / f"{name}.json").read_bytes()
    fw, n = load_framework(db, raw)
    db.flush()
    assert n == EXPECTED[name][0]
    rows = db.scalars(select(Requirement).where(Requirement.framework_id == fw.id)).all()
    assert {r.type.value for r in rows} == {EXPECTED[name][1]}


def test_scanned_decrees_have_no_unconfirmed_ocr_gap():
    """Aucun article comblé « à vérifier » ne reste : les trois manques de l'OCR ont été confirmés à la page."""
    for name in sorted(VERIFIED_AGAINST_SOURCE):
        doc = json.loads((FW / f"{name}.json").read_text(encoding="utf-8"))
        assert not [r for r in doc["requirements"] if "[à vérifier : OCR]" in r["title"]], name
        numbers = [int(r["ref"].rsplit("Art.", 1)[1]) for r in doc["requirements"]]
        assert numbers == list(range(1, len(numbers) + 1)), "numérotation continue, sans trou ni doublon"
        assert "Vérifié le 2026-12-23" in doc["license_note"]
