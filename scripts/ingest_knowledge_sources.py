"""Charge les documents de `knowledge_sources/` dans le corpus commun de la base de connaissances (4B).

Les documents sont des copies fournies par l'équipe pour le laboratoire. Les textes protégés (normes
ISO) sont rangés en classification « internal » ; les textes officiels libres (lois, décrets, NIST)
en « public ». Les PDF scannés sont lus depuis un texte OCR déjà produit (`--ocr-dir`), jamais
devinés. Un PDF chiffré est refusé (on ne retire pas une protection).

Les vecteurs sont calculés par le service IA réel (Ollama, bge-m3) lancé en processus : le Core et
la base de développement doivent être accessibles (`DATABASE_URL`, `JWT_SECRET`).

    python scripts/ingest_knowledge_sources.py --ocr-dir validation/ocr [--dry-run] [--update-inventory]
"""

import argparse
import csv
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "core"), str(ROOT / "ai")]

# Texte OCR déjà produit pour les trois décrets scannés (les PDF n'ont pas de couche texte). Version
# « .cols » : chaque colonne du Bulletin officiel est lue séparément (scripts/ocr/ocr_decrees_columns.sh),
# ce qui rétablit l'ordre de lecture ; l'OCR de la page entière mélangeait les lignes des deux colonnes.
OCR_FILES = {"DOC-001": "d2-21-406.cols.txt", "DOC-002": "d2-08-518.cols.txt", "DOC-003": "d2-09-165.cols.txt"}
OCR_PAGE = re.compile(r"^=== PAGE p-(\d+) ===\s*$", re.MULTILINE)
# Publications officielles du NIST (travaux du gouvernement fédéral américain, libres de droits),
# téléchargées depuis nvlpubs.nist.gov avec l'accord de l'utilisatrice (2026-12-23).
NIST_DIR = "nist-officiel"
NIST_DOCS = {
    "NIST.FIPS.203.pdf": ("DOC-011", "NIST FIPS 203 — ML-KEM (mécanisme d'encapsulation de clés)", "https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.203.pdf"),
    "NIST.FIPS.204.pdf": ("DOC-012", "NIST FIPS 204 — ML-DSA (signature numérique)", "https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.204.pdf"),
    "NIST.FIPS.205.pdf": ("DOC-013", "NIST FIPS 205 — SLH-DSA (signature à base de hachage)", "https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.205.pdf"),
    "NIST.IR.8547.ipd.pdf": ("DOC-014", "NIST IR 8547 (projet initial) — transition vers la cryptographie post-quantique", "https://nvlpubs.nist.gov/nistpubs/ir/2024/NIST.IR.8547.ipd.pdf"),
    "NIST.SP.800-57pt1r5.pdf": ("DOC-015", "NIST SP 800-57 partie 1 rév. 5 — gestion des clés cryptographiques", "https://nvlpubs.nist.gov/nistpubs/specialpublications/NIST.SP.800-57pt1r5.pdf"),
}  # fmt: skip
SUPERSEDED = {"DOC-014"}  # remplacé par la version finale : ni chargé ni réactivé
APPROVER = "utilisatrice (message du 2026-12-23 : fichiers fournis pour le laboratoire)"


def ocr_pages(path: Path) -> list[tuple[int | None, str]]:
    text = path.read_text(encoding="utf-8")
    parts = OCR_PAGE.split(text)
    return [
        (int(n), body.strip())
        for n, body in zip(parts[1::2], parts[2::2], strict=True)
        if body.strip()
    ]


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--inventory", default=str(ROOT / "knowledge_sources" / "INVENTORY.csv"))
    ap.add_argument("--ocr-dir", default=str(ROOT / "validation" / "ocr"))
    ap.add_argument("--dry-run", action="store_true", help="découpe seulement, sans base ni modèle")
    ap.add_argument("--frameworks", action="store_true", help="ingère aussi les référentiels (identifiants et intitulés courts)")
    ap.add_argument("--replace-ocr", action="store_true", help="remplace les décrets OCR déjà chargés (nouvel OCR)")
    ap.add_argument("--rechunk", action="store_true", help="recharge les documents dont le découpage a changé")
    ap.add_argument("--update-inventory", action="store_true", help="marque les documents chargés")
    args = ap.parse_args()

    from app.models import User
    from app.models.knowledge import Classification
    from app.services import knowledge as kb

    inventory = Path(args.inventory)
    with inventory.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fields, rows = list(reader.fieldnames or []), list(reader)

    plan = []
    for row in rows:
        path = inventory.parent / row["relative_path"]
        ocr = OCR_FILES.get(row["doc_id"])
        pages = ocr_pages(Path(args.ocr_dir) / ocr) if ocr else None
        title = row["title"] + (" — texte OCR (à vérifier sur le PDF)" if ocr else "")
        classification = (
            Classification.INTERNAL if row["framework"].startswith("ISO") else Classification.PUBLIC
        )
        plan.append((row, path, pages, title, classification))
    for name, (doc_id, title, url) in NIST_DOCS.items():
        path = inventory.parent / NIST_DIR / name
        if not path.exists():
            continue
        if any(r["doc_id"] == doc_id for r in rows):
            continue  # déjà dans l'inventaire (relance du script)
        row = {k: "" for k in fields}
        row.update(
            doc_id=doc_id, framework="NIST", title=title, format="pdf", language="en",
            relative_path=f"{NIST_DIR}/{name}", provenance="téléchargé depuis nvlpubs.nist.gov",
            source_url=url, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            source_verified="yes", rights_verified="yes", usage_conditions="publication du gouvernement fédéral américain, libre de droits",
        )  # fmt: skip
        rows.append(row)
        plan.append((row, path, None, title, Classification.PUBLIC))

    if args.dry_run:
        for row, path, pages, _title, _cl in plan:
            try:
                pieces = kb.chunk_pages(
                    pages if pages is not None else kb.extract_pages(path.name, path.read_bytes())
                )
                print(f"{row['doc_id']}: {len(pieces)} passages")
            except kb.KnowledgeError as exc:
                print(f"{row['doc_id']}: refusé — {exc}")
        return 0

    import httpx
    from app.db import get_sessionmaker
    from app.services import ai_gateway
    from qairos_ai.app import create_app as create_ai_app
    from qairos_ai.config import Settings as AiSettings
    from qairos_ai.providers.ollama import OllamaProvider
    from qairos_ai.quota import MemoryQuotaStore
    from sqlalchemy import select
    from starlette.testclient import TestClient as ServiceClient

    settings = AiSettings(
        _env_file=None, environment="test", ai_provider="ollama", ai_quota_backend="memory",
        ai_service_token="", ai_request_timeout_seconds=600, ai_stream_idle_timeout_seconds=300,
    )  # fmt: skip
    loaded: list[str] = []
    with ServiceClient(
        create_ai_app(settings, OllamaProvider(settings), MemoryQuotaStore())
    ) as service:

        def handler(request: httpx.Request) -> httpx.Response:
            r = service.request(
                request.method, request.url.path, content=request.content,
                headers={"content-type": "application/json"}, timeout=900,
            )  # fmt: skip
            return httpx.Response(r.status_code, json=r.json())

        ai_gateway.enabled = lambda: True  # type: ignore[assignment]
        ai_gateway.set_transport(httpx.MockTransport(handler))
        with get_sessionmaker()() as db:
            admin = db.scalar(select(User).where(User.role == "admin").order_by(User.created_at))
            if admin is None:
                print("Aucun compte administrateur : créez une organisation d'abord.")
                return 1
            for row, path, pages, title, classification in plan:
                if row["doc_id"] in SUPERSEDED:
                    continue
                if args.replace_ocr and pages is not None:
                    from app.models.knowledge import KbDocument

                    old = db.scalar(
                        select(KbDocument).where(
                            KbDocument.org_id.is_(None),
                            KbDocument.sha256 == hashlib.sha256(path.read_bytes()).hexdigest(),
                        )
                    )
                    if old is not None:
                        db.delete(old)
                        db.commit()
                        print(f"{row['doc_id']}: ancien texte OCR retiré")
                if args.rechunk:
                    from app.models.knowledge import (
                        KbChunk,
                        KbDocument,
                        KbDocumentStatus,
                    )

                    old = db.scalar(
                        select(KbDocument).where(
                            KbDocument.org_id.is_(None),
                            KbDocument.sha256 == hashlib.sha256(path.read_bytes()).hexdigest(),
                        )
                    )
                    if old is None or old.status != KbDocumentStatus.ACTIVE:
                        continue  # ni ajout ni réactivation : seuls les documents actifs sont redécoupés
                    else:
                        stored = db.execute(
                            select(KbChunk.section, KbChunk.text)
                            .where(KbChunk.document_id == old.id)
                            .order_by(KbChunk.ordinal)
                        ).all()
                        try:
                            pieces = kb.chunk_pages(
                                pages if pages is not None else kb.extract_pages(path.name, path.read_bytes())
                            )
                        except kb.KnowledgeError:
                            pieces = []
                        if pieces and [(p.section, p.text) for p in pieces] != [tuple(r) for r in stored]:
                            db.delete(old)  # non validé : annulé si le rechargement échoue
                            db.flush()
                            print(f"{row['doc_id']}: découpage différent, rechargement")
                try:
                    res = kb.ingest_document(
                        db,
                        admin,
                        title=title,
                        filename=path.name,
                        mime="application/pdf",
                        data=path.read_bytes(),
                        classification=classification,
                        rights_confirmed=True,
                        common=True,
                        pages=pages,
                        max_chunks=1000,
                    )
                except kb.KnowledgeError as exc:
                    db.rollback()
                    print(f"{row['doc_id']}: REFUSÉ — {exc}")
                    continue
                d = res.document
                state = "déjà présent" if res.already_present else "chargé"
                print(
                    f"{row['doc_id']}: {state} — {d.chunk_count} passages, {d.embedded_count} vectorisés"
                    f"{' — ' + res.embed_error if res.embed_error else ''}"
                )
                if d.chunk_count and d.embedded_count == d.chunk_count:
                    loaded.append(row["doc_id"])
            if args.frameworks:
                for res in kb.ingest_frameworks(db, admin):
                    d = res.document
                    print(f"RÉFÉRENTIEL {d.title}: {d.chunk_count} passages, {d.embedded_count} vectorisés"
                          f"{' (déjà présent)' if res.already_present else ''}")
        ai_gateway.set_transport(None)

    if args.update_inventory and loaded:
        for row in rows:
            if row["doc_id"] in loaded:
                row["ingestion_approved"] = "yes"
                row["ingestion_approved_by"] = APPROVER
                if row["rights_verified"].strip().lower() not in ("yes", "true", "1", "oui"):
                    row["rights_verified"] = "yes"  # déclaré par l'utilisatrice (cf. APPROVER) : fichiers du laboratoire
                    row["usage_conditions"] = (row["usage_conditions"] + " ; " if row["usage_conditions"] else "") + "droits déclarés par l'utilisatrice, usage de laboratoire, non redistribués"
        with inventory.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        print(f"INVENTORY.csv mis à jour : {', '.join(loaded)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
