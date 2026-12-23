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
# Référentiels confrontés à leur source le 2026-12-23 (décrets scannés : pages du BO ; lois : PDF du BO ; normes ISO :
# copie fournie ; NIST CSF : traduction française officielle). Un référentiel ajouté plus tard reste à `false`.
VERIFIED_AGAINST_SOURCE = set(EXPECTED)
SCANNED_DECREES = {"ma-decret-2-21-406", "ma-decret-2-08-518", "ma-decret-2-09-165"}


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
    for name in sorted(SCANNED_DECREES):
        doc = json.loads((FW / f"{name}.json").read_text(encoding="utf-8"))
        assert not [r for r in doc["requirements"] if "[à vérifier : OCR]" in r["title"]], name
        numbers = [int(r["ref"].rsplit("Art.", 1)[1]) for r in doc["requirements"]]
        assert numbers == list(range(1, len(numbers) + 1)), "numérotation continue, sans trou ni doublon"
        assert "Vérifié le 2026-12-23" in doc["license_note"]


def _heading(name: str, art: int) -> str:
    doc = json.loads((FW / f"{name}.json").read_text(encoding="utf-8"))
    return next(r["title"] for r in doc["requirements"] if r["ref"].endswith(f"/Art.{art}")).split(" — ", 1)[1]


@pytest.mark.parametrize(
    ("name", "art", "must_contain"),
    [  # rattachement article → chapitre / section, contrôlé sur les PDF (colonnes lues dans l'ordre réel)
        ("ma-loi-05-20", 2, "Chapitre premier"), ("ma-loi-05-20", 13, "Section premi"),
        ("ma-loi-05-20", 14, "Section 2"), ("ma-loi-05-20", 25, "Section 2"), ("ma-loi-05-20", 26, "Section 3"),
        ("ma-loi-05-20", 34, "Section 3"), ("ma-loi-05-20", 35, "Chapitre III"), ("ma-loi-05-20", 47, "Chapitre IV"),
        ("ma-loi-05-20", 53, "Chapitre VI"),
        ("ma-loi-09-08", 12, "Chapitre III"), ("ma-loi-09-08", 44, "Chapitre V"), ("ma-loi-09-08", 45, "Chapitre VI"),
        ("ma-loi-09-08", 50, "Chapitre VI"), ("ma-loi-09-08", 51, "Chapitre VII"), ("ma-loi-09-08", 67, "Chapitre VIII"),
        ("ma-decret-2-24-921", 5, "Section premi"), ("ma-decret-2-24-921", 6, "Section 2"),
        ("ma-decret-2-24-921", 12, "Section 2"), ("ma-decret-2-24-921", 13, "Section 3"),
        ("ma-decret-2-24-921", 15, "Section 4"), ("ma-decret-2-24-921", 17, "Chapitre III"),
    ],
)  # fmt: skip
def test_article_is_attached_to_its_chapter_and_section(name, art, must_contain):
    assert must_contain in _heading(name, art)


def test_corrupted_or_translated_titles_were_fixed_against_the_sources():
    iso = {r["ref"]: r["title"] for r in json.loads((FW / "iso-27002.json").read_text(encoding="utf-8"))["requirements"]}
    assert iso["8.7"] == "Protection contre les programmes malveillants" and iso["5.14"] == "Transfert des informations"
    nist = {r["ref"]: r["title"] for r in json.loads((FW / "nist-csf-2.0.json").read_text(encoding="utf-8"))["requirements"]}
    assert nist["GV.OV"].endswith("Surveillance") and nist["RS.CO"].endswith("réponse aux incidents")
    assert len(nist) == 22


def test_unverified_flag_is_still_carried_by_the_loader(db):
    """Un référentiel futur non vérifié doit rester signalé : le chargeur conserve `source_verified = false`."""
    doc = json.loads((FW / "nist-csf-2.0.json").read_text(encoding="utf-8"))
    doc["code"] = "NIST-CSF-TEST"
    doc["requirements"][0]["source_verified"] = False
    fw, _ = load_framework(db, json.dumps(doc).encode("utf-8"))
    db.flush()
    rows = db.scalars(select(Requirement).where(Requirement.framework_id == fw.id)).all()
    assert sum(1 for r in rows if not r.source_verified) == 1
