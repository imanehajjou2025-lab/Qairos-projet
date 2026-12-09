"""Synchronise knowledge_sources/INVENTORY.csv avec les fichiers présents : ajoute une ligne par document
inconnu (SHA-256 calculé) ; ne modifie JAMAIS une décision humaine existante (source_verified, rights_verified,
ingestion_approved). Les nouvelles lignes sont prudentes : unknown / unknown / no.
Usage : python -I scripts/inventory_sync.py"""
import csv
import hashlib
import unicodedata
from pathlib import Path

KS = Path(__file__).resolve().parents[1] / "knowledge_sources"
INV = KS / "INVENTORY.csv"
# Métadonnées déduites du contenu des documents (à confirmer par l'humain) ; clé = SHA-256 complet préfixé.
HINTS = {
    "843a6728": ("ISO/IEC 27001", "ISO/IEC 27001:2022 — exigences du SMSI", "2022", "en", "Copie en anglais, nom « rm »."),
    "bb9b331d": ("ISO/IEC 27005", "ISO/IEC 27005:2018 — gestion des risques", "2018", "en", ""),
    "6501771d": ("ISO/IEC 27002", "ISO/IEC 27002:2022 — mesures de sécurité", "2022", "fr",
                 "Filigrane « iTeh STANDARD PREVIEW » : copie d'aperçu, pas un exemplaire acheté propre."),
    "cb2659b0": ("NIST CSF", "NIST CSWP 29 — Cybersecurity Framework 2.0 (traduction française)", "2.0", "fr",
                 "Traduction ; vérifier si elle est officielle (NIST) ou non."),
    "e97d5547": ("Maroc", "Décret n° 2-21-406", "2021", "fr", "PDF scanné sans couche texte : OCR requis (non fait)."),
    "dc567e6b": ("Maroc", "Décret n° 2-08-518 (cryptographie)", "2008", "fr", "PDF scanné sans couche texte : OCR requis (non fait)."),
    "10aa2c96": ("Maroc", "Décret n° 2-09-165 (application loi 09-08)", "2009", "fr", "PDF scanné sans couche texte : OCR requis (non fait)."),
    "9d748913": ("Maroc", "Décret n° 2-24-921 (services Cloud)", "2024", "fr", "Extrait du BO n° 7380 ; texte extrait."),
    "4b5e9105": ("Maroc", "Loi n° 09-08 (données personnelles)", "2009", "fr", "Extrait du BO n° 5714 ; texte extrait."),
    "b936063d": ("Maroc", "Loi n° 05-20 (cybersécurité)", "2020", "fr", "Extrait du BO n° 6906 ; texte extrait."),
}
COLS = next(csv.reader(INV.open(encoding="utf-8")))
rows = list(csv.DictReader(INV.open(encoding="utf-8")))
known = {r["sha256"] for r in rows}
for f in sorted(p for p in KS.rglob("*") if p.suffix.lower() in {".pdf", ".docx", ".md", ".txt"} and p.name != "README.md"):
    h = hashlib.sha256(f.read_bytes()).hexdigest()
    if h in known:
        continue
    fw, title, ed, lang, note = HINTS.get(h[:8], ("", f.stem, "", "", ""))
    rel = f.relative_to(KS).as_posix()
    rows.append({c: "" for c in COLS} | {
        "doc_id": f"DOC-{len(rows) + 1:03d}", "framework": fw, "title": title, "version_edition": ed, "language": lang,
        "format": f.suffix[1:], "relative_path": unicodedata.normalize("NFC", rel), "provenance": "dépôt local fourni par l'équipe",
        "sha256": h, "source_verified": "unknown", "rights_verified": "unknown", "ingestion_approved": "no", "notes": note})
with INV.open("w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, COLS)
    w.writeheader()
    w.writerows(rows)
print(len(rows), "documents inventoriés")
