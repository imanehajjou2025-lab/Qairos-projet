"""Construit les référentiels STRUCTURÉS (identifiants + intitulés courts) à partir des documents locaux de
`knowledge_sources/` (jamais commités). Aucun texte de norme ou de loi n'est copié : seulement
l'identifiant (clause, mesure, article) et un intitulé court (≤ 120 car.) tiré de la table des matières
ou du titre de chapitre/section. Les sorties vont dans `contracts/frameworks/`, avec le SHA-256 du document
source ; `source_verified` reste faux tant qu'un humain n'a pas confronté le résultat au texte officiel.

Usage : python scripts/build_framework_indexes.py            (nécessite `pdftotext`)
"""
import hashlib
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KS = ROOT / "knowledge_sources"
OUT = ROOT / "contracts" / "frameworks"
MAXT = 120


def text(pdf: Path, layout: bool) -> str:
    args = ["pdftotext", "-enc", "UTF-8"] + (["-layout"] if layout else []) + [str(pdf), "-"]
    out = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False).stdout
    return re.sub(r"iTeh STANDARD PREVIEW|\(standards\.iteh\.ai\)", " ", out)  # filigrane des copies d'aperçu


def sha(pdf: Path) -> str:
    return hashlib.sha256(pdf.read_bytes()).hexdigest()


def short(s: str) -> str:
    s = re.sub(r"[\s\u200b]+", " ", s).strip(" .:-—")
    return s if len(s) <= MAXT else s[: MAXT - 1].rstrip() + "…"


def find(folder: str, *needles: str) -> Path:
    for f in sorted((KS / folder).glob("*.pdf")):
        norm = unicodedata.normalize("NFKD", f.name).lower()
        if all(n.lower() in norm for n in needles):
            return f
    raise SystemExit(f"document introuvable : {folder} {needles}")


TOC = re.compile(r"^\s*(?P<ref>(?:A\.)?\d+(?:\.\d+){0,2})\s+(?P<title>[^\n.]{3,}?)\s*\.{4,}", re.MULTILINE)


def toc_items(txt: str, accept) -> list[tuple[str, str]]:
    seen, out = set(), []
    for m in TOC.finditer(txt):
        ref, title = m.group("ref"), short(m.group("title"))
        if accept(ref) and ref not in seen:
            seen.add(ref)
            out.append((ref, title))
    return out


def write(code: str, name: str, version: str, source: str, url: str | None, published: str | None, note: str,
          items: list[tuple[str, str, str]], pdf: Path | None) -> None:
    doc = {"code": code, "name": name, "version": version, "source": source, "source_url": url,
           "license_note": note, "published_on": published,
           "source_document_sha256": sha(pdf) if pdf else None,
           "requirements": [{"ref": r, "title": t, "type": ty, "source_verified": False} for r, t, ty in items]}
    if not doc["source_url"]: del doc["source_url"]
    if not doc["published_on"]: del doc["published_on"]
    if not doc["source_document_sha256"]: del doc["source_document_sha256"]
    refs = [i[0] for i in items]
    assert len(refs) == len(set(refs)) and refs, code
    (OUT / f"{code.lower()}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{code} {version}: {len(items)} entrées")


# Intitulés dont la table des matières est illisible dans la copie fournie. Repris des intitulés officiels
# français de la norme : à confronter au document propre (source_verified reste faux pour tout le référentiel).
FALLBACK_27002 = {"5.9": "Inventaire des informations et autres actifs associés",
                  "5.10": "Utilisation correcte des informations et autres actifs associés",
                  "5.14": "Transfert de l'information", "8.8": "Gestion des vulnérabilités techniques"}


def iso27002() -> list[tuple[str, str]]:
    pdf = find("ISO", "27002")
    items = toc_items(text(pdf, True), lambda r: re.fullmatch(r"[5-8]\.\d{1,2}", r) and int(r.split(".")[1]) <= 37)
    found = dict(items)
    for ref, title in FALLBACK_27002.items():  # intitulés illisibles dans la copie (filigrane) : repris à la main
        found.setdefault(ref, title)
    order = lambda r: tuple(int(x) for x in r.split("."))
    return pdf, sorted(found.items(), key=lambda kv: order(kv[0]))


def laws(pdf: Path, prefix: str, label: str) -> list[tuple[str, str, str]]:
    """Articles et intitulés de chapitre / section (jamais le contenu des articles)."""
    lines = [ln.strip() for ln in text(pdf, False).splitlines()]
    heading, items = "Dispositions", {}
    head_re = re.compile(r"^(Chapitre|CHAPITRE|Titre|TITRE|Section|SECTION)\s+([^\s:.–-]+)\s*[:.–-]*\s*(.*)$")
    art_re = re.compile(r"^(?:Article|ARTICLE|ART\.)\s+(premier|PREMIER|\d+(?:\s*[-–]\s*\d+|\s+bis|\s+ter)?)\b")
    art_mid = re.compile(r"(?<![\w'’])Article\s+(premier|\d+(?:\s*(?:bis|ter))?)(?=\s*$|\s+[A-ZÉÈÀ])")  # « … Article 12 » en milieu de ligne
    for k, line in enumerate(lines):
        mh = head_re.match(line)
        if mh and len(line) < 160:
            rest = mh.group(3)
            if not rest:  # l'intitulé est sur la ligne suivante
                nxt = next((x for x in lines[k + 1 : k + 3] if x and not art_re.match(x)), "")
                rest = nxt if len(nxt) < 140 else ""
            rest = art_mid.sub("", rest).strip()  # « Section 2. – Titre Article 21 » : l'article suit sur la même ligne
            if rest:
                heading = short(f"{mh.group(1).capitalize()} {mh.group(2)} — {rest}")
            if not art_mid.search(line):
                continue
        for ma in list(art_re.finditer(line)) + list(art_mid.finditer(line)):
            n = "1" if ma.group(1).lower() == "premier" else re.sub(r"\s+", "", ma.group(1))
            items.setdefault(f"{prefix}/Art.{n}", f"{label}, art. {n} — {heading}")
    return [(r, short(t), "regulatory") for r, t in items.items()]


def main() -> int:
    OUT.mkdir(exist_ok=True)
    pdf, i2 = iso27002()
    write("ISO-27002", "ISO/IEC 27002 — Mesures de sécurité de l'information", "2022", "ISO/IEC 27002:2022 (titres des mesures)", None, "2022-02-15",
          "Norme ISO protégée : seuls identifiants et intitulés courts sont repris (aucun texte). Usage interne.",
          [(r, t, "recommendation") for r, t in i2], pdf)
    write("ISO-27001-ANNEXA", "ISO/IEC 27001 — Annexe A (mesures de référence)", "2022", "ISO/IEC 27001:2022, Annexe A (mêmes mesures que 27002:2022)", None, "2022-10-25",
          "Norme ISO protégée : seuls identifiants et intitulés courts sont repris (aucun texte). Usage interne.",
          [(f"A.{r}", t, "normative") for r, t in i2], pdf)
    p27001 = find("ISO", "27001")
    cl = toc_items(text(p27001, True), lambda r: re.fullmatch(r"(?:[4-9]|10)(?:\.\d)?", r))
    write("ISO-27001", "ISO/IEC 27001 — Exigences du SMSI (clauses 4 à 10)", "2022", "ISO/IEC 27001:2022 (titres des clauses)", None, "2022-10-25",
          "Norme ISO protégée : seuls identifiants et intitulés courts sont repris (aucun texte). Usage interne.",
          [(r, t, "normative") for r, t in cl], p27001)
    p27005 = find("ISO", "27005")
    rm = toc_items(text(p27005, True), lambda r: re.fullmatch(r"(?:[6-9]|1[0-2])(?:\.\d)?", r))
    write("ISO-27005", "ISO/IEC 27005 — Gestion des risques liés à la sécurité de l'information", "2018", "ISO/IEC 27005:2018 (titres des clauses)", None, "2018-07-01",
          "Norme ISO protégée : seuls identifiants et intitulés courts sont repris (aucun texte). Usage interne.",
          [(r, t, "recommendation") for r, t in rm], p27005)
    p0908 = find("autres", "loi-09-08")
    write("MA-LOI-09-08", "Loi marocaine n° 09-08 — Protection des données à caractère personnel", "2009-02-18", "Bulletin officiel (texte de loi)", None, "2009-02-18",
          "Texte officiel marocain : identifiants d'articles et titres de chapitres/sections uniquement. À confronter au BO avant source_verified.",
          laws(p0908, "L09-08", "Loi 09-08"), p0908)
    p0520 = find("autres", "loi 05-20")
    write("MA-LOI-05-20", "Loi marocaine n° 05-20 — Cybersécurité", "2020-07-25", "Dahir n° 1-20-69 (BO n° 6906, 6-8-2020)", None, "2020-07-25",
          "Texte officiel marocain : identifiants d'articles et titres de chapitres/sections uniquement. À confronter au BO avant source_verified.",
          laws(p0520, "L05-20", "Loi 05-20"), p0520)
    p24 = find("autres", "921")
    write("MA-DECRET-2-24-921", "Décret n° 2-24-921 — Recours aux prestataires Cloud (entités et IIV)", "2024-10-22", "Bulletin officiel n° 7380 (20-2-2025)", None, "2024-10-22",
          "Texte officiel marocain : identifiants d'articles et titres de chapitres uniquement. À confronter au BO avant source_verified.",
          laws(p24, "D2-24-921", "Décret 2-24-921"), p24)
    return 0


if __name__ == "__main__":
    sys.exit(main())
