"""Phase 1 — invariants d'architecture et de gouvernance des sources (régression).

Vérifie : séparation Core / service IA, protection de `knowledge_sources/`, typage des exigences
(obligation légale ≠ exigence normative ≠ recommandation), existence des trois moteurs métier.
Tests statiques (analyse du code et de la configuration Git), sans base de données.
"""

import ast
import csv
import subprocess  # noqa: S404
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def imported_modules(directory: Path) -> set[str]:
    mods: set[str] = set()
    for f in directory.rglob("*.py"):
        if ".venv" in f.parts or "tests" in f.parts:
            continue
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                mods |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                mods.add(node.module.split(".")[0])
    return mods


def test_ai_service_has_no_direct_access_to_core_data():
    """Le service IA ne touche ni la base du Core ni son code : uniquement HTTP + son propre état."""
    mods = imported_modules(ROOT / "ai" / "qairos_ai")
    assert not mods & {"sqlalchemy", "psycopg", "psycopg2", "alembic", "app"}, mods


def test_core_does_not_import_the_ai_service_code():
    assert "qairos_ai" not in imported_modules(ROOT / "core" / "app")


def test_three_business_engines_exist_and_are_separate():
    eng = ROOT / "core" / "app" / "engines"
    assert (eng / "threat").is_dir()  # Q-THREAT
    assert (eng / "quantum" / "risk_engine").is_dir() and (eng / "quantum" / "temporal_engine").is_dir()  # Q-CLOCK
    assert (ROOT / "core" / "app" / "services" / "remediation.py").is_file()  # Q-CONTROL


def test_requirement_types_separate_law_norm_and_recommendation():
    from app.models.risk import RequirementType

    assert {t.value for t in RequirementType} == {"normative", "recommendation", "regulatory"}


# --- protection des sources documentaires ------------------------------------------------------


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)  # noqa: S603, S607


def test_knowledge_sources_are_never_tracked_beyond_readme_and_inventory():
    tracked = set(git("ls-files", "knowledge_sources").stdout.split())
    assert tracked <= {"knowledge_sources/README.md", "knowledge_sources/INVENTORY.csv"}


@pytest.mark.parametrize("name", ["ISO/27001.pdf", "NIST/csf.pdf", "autres/loi-09-08.pdf", "x.docx"])
def test_documents_dropped_in_knowledge_sources_are_git_ignored(name):
    assert git("check-ignore", "-q", f"knowledge_sources/{name}").returncode == 0


def test_knowledge_sources_excluded_from_docker_contexts():
    assert "knowledge_sources" in (ROOT / ".dockerignore").read_text()


def test_inventory_keeps_three_distinct_statuses_and_no_unauthorised_ingestion():
    with (ROOT / "knowledge_sources" / "INVENTORY.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = set(csv.DictReader(open(ROOT / "knowledge_sources" / "INVENTORY.csv", encoding="utf-8")).fieldnames or [])
    assert {"source_verified", "rights_verified", "ingestion_approved", "ingestion_approved_by"} <= fields
    for r in rows:  # aucune ingestion approuvée sans droits vérifiés et approbateur nommé
        if r["ingestion_approved"].strip().lower() in ("true", "1", "yes", "oui"):
            assert r["rights_verified"].strip().lower() in ("true", "1", "yes", "oui")
            assert r["ingestion_approved_by"].strip()


def test_no_framework_content_beyond_short_titles_in_repo_reference_files():
    """Les référentiels fournis contiennent identifiants et intitulés courts, pas le texte des normes."""
    import json

    for f in (ROOT / "contracts" / "frameworks").glob("*.json"):
        data = json.loads(f.read_text(encoding="utf-8"))
        reqs = data.get("requirements", [])
        assert reqs, f.name
        assert all(len(r.get("short_text") or "") <= 400 for r in reqs), f.name
