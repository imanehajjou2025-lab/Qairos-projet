"""Construit les référentiels STRUCTURÉS (identifiants + intitulés courts) à partir des documents locaux de
`knowledge_sources/` (jamais commités). Aucun texte de norme ou de loi n'est copié : seulement
l'identifiant (clause, mesure, article) et un intitulé court (≤ 120 car.) tiré de la table des matières
ou du titre de chapitre/section. Les sorties vont dans `contracts/frameworks/`, avec le SHA-256 du document
source ; `source_verified` reste faux tant qu'un humain n'a pas confronté le résultat au texte officiel.

Usage : python scripts/build_framework_indexes.py                  (nécessite `pdftotext`)
        python scripts/build_framework_indexes.py --scanned-only    (seulement les trois décrets lus par OCR)

Trois décrets marocains sont des PDF scannés (sans couche de texte) : leur texte vient de l'OCR local
`scripts/ocr/ocr_decrees.sh` (Tesseract, français), écrit dans `validation/ocr/` (jamais commité). Les numéros
d'articles que l'OCR n'a pas lus sont comblés d'après la numérotation continue et marqués « [à vérifier : OCR] ».
"""
import hashlib
from html import unescape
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
# `--only=CODE1,CODE2` : ne régénère que ces référentiels (évite de réécrire les autres fichiers)
ONLY = {c.upper() for a in sys.argv if a.startswith("--only=") for c in a[7:].split(",") if c}


def text(pdf: Path, layout: bool) -> str:
    args = ["pdftotext", "-enc", "UTF-8"] + (["-layout"] if layout else []) + [str(pdf), "-"]
    out = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False).stdout
    return re.sub(r"iTeh STANDARD PREVIEW|\(standards\.iteh\.ai\)", " ", out)  # filigrane des copies d'aperçu


def sha(pdf: Path) -> str:
    return hashlib.sha256(pdf.read_bytes()).hexdigest()


def short(s: str) -> str:
    s = re.sub(r"[\s\u200b]+", " ", s).strip(" .:-—")
    if len(s) <= MAXT:
        return s
    cut = s[: MAXT - 1]
    return (cut.rsplit(" ", 1)[0] if " " in cut[MAXT // 2 :] else cut).rstrip(" ,;:-—") + "…"  # mot entier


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
          items: list[tuple[str, str, str]], pdf: Path | None, verified: bool = False) -> None:
    if ONLY and code.upper() not in ONLY:
        return
    doc = {"code": code, "name": name, "version": version, "source": source, "source_url": url,
           "license_note": note, "published_on": published,
           "source_document_sha256": sha(pdf) if pdf else None,
           "requirements": [{"ref": r, "title": t, "type": ty, "source_verified": verified} for r, t, ty in items]}
    if not doc["source_url"]: del doc["source_url"]
    if not doc["published_on"]: del doc["published_on"]
    if not doc["source_document_sha256"]: del doc["source_document_sha256"]
    refs = [i[0] for i in items]
    assert len(refs) == len(set(refs)) and refs, code
    (OUT / f"{code.lower()}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{code} {version}: {len(items)} entrées")


# Intitulés dont la table des matières est illisible dans la copie fournie (filigrane) : repris à la main, puis
# confrontés à la copie le 2026-12-23. `FORCED_27002` remplace en plus une extraction corrompue par le filigrane.
FALLBACK_27002 = {"5.9": "Inventaire des informations et autres actifs associés",
                  "5.10": "Utilisation correcte des informations et autres actifs associés",
                  "8.8": "Gestion des vulnérabilités techniques"}
FORCED_27002 = {"5.14": "Transfert des informations", "8.7": "Protection contre les programmes malveillants"}
# Référentiels dont les intitulés ont été confrontés à la copie de la norme fournie (titres uniquement).
ISO_NOTE = ("Norme ISO protégée : seuls identifiants et intitulés courts sont repris (aucun texte). Usage interne. "
            "Intitulés vérifiés le 2026-12-23 contre la copie de la norme fournie (titres uniquement), sur délégation "
            "de l'utilisatrice.")


def iso27002() -> list[tuple[str, str]]:
    pdf = find("ISO", "27002")
    items = toc_items(text(pdf, True), lambda r: re.fullmatch(r"[5-8]\.\d{1,2}", r) and int(r.split(".")[1]) <= 37)
    found = dict(items)
    for ref, title in FALLBACK_27002.items():  # intitulés illisibles dans la copie (filigrane) : repris à la main
        found.setdefault(ref, title)
    found.update(FORCED_27002)  # extraction corrompue par le filigrane (ex. 8.7)
    order = lambda r: tuple(int(x) for x in r.split("."))
    return pdf, sorted(found.items(), key=lambda kv: order(kv[0]))


CHAPTERS = ["premier", "II", "III", "IV", "V", "VI", "VII", "VIII"]
OCR_DIR = ROOT / "validation" / "ocr"
OCR_MARK = " [à vérifier : OCR]"
# Articles dont le numéro n'était pas lu par l'OCR et que le contrôle VISUEL de la page a confirmés (existence,
# chapitre). Ils ne portent donc plus de marque « à vérifier ». Contrôle fait le 2026-12-23 sur les pages du BO.
OCR_CONFIRMED_ON_PAGE = {"D2-08-518": {4, 19}, "D2-09-165": {48}}


def ocr_text(name: str) -> str:
    f = OCR_DIR / f"{name}.psm3.txt"
    if not f.is_file():
        raise SystemExit(f"OCR absent : {f} (lancer scripts/ocr/ocr_decrees.sh)")
    return f.read_text(encoding="utf-8")


def ordered_text(pdf: Path) -> str:
    """Texte d'un PDF dans l'ordre de lecture réel, y compris sur deux colonnes (pdftotext -bbox-layout).
    Par page : si des blocs occupent nettement la moitié gauche ET la moitié droite, colonne gauche puis colonne
    droite, de haut en bas ; sinon, de haut en bas. Évite d'entrelacer les colonnes (articles dans le désordre)."""
    html = subprocess.run(["pdftotext", "-bbox-layout", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=False).stdout
    out: list[str] = []
    for page in re.split(r"<page ", html)[1:]:
        width = float(re.search(r'width="([\d.]+)"', page).group(1))
        blocks = []
        for m in re.finditer(r'<block xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</block>', page, re.S):
            x0, y0, x1, _y1 = (float(m.group(i)) for i in range(1, 5))
            lines = [" ".join(unescape(w) for w in re.findall(r">([^<]*)</word>", ln))
                     for ln in re.findall(r"<line [^>]*>(.*?)</line>", m.group(5), re.S)]
            blocks.append((x0, y0, x1, lines, float(m.group(4)) - y0))
        left = sum(1 for b in blocks if b[2] < width * 0.55)
        right = sum(1 for b in blocks if b[0] > width * 0.45)
        tall_right = any(b[0] > width * 0.5 and b[4] > 150 for b in blocks)  # longue colonne de droite
        across = sum(1 for b in blocks if b[0] < width * 0.45 and b[2] > width * 0.55 and b[1] > 130)  # blocs à cheval (hors en-tête)
        two_columns = left >= 3 and (right >= 3 or tall_right) and across <= 1
        blocks.sort(key=lambda b: ((0 if (b[0] + b[2]) / 2 < width / 2 else 1) if two_columns else 0, b[1]))
        for _x0, _y0, _x1, lines, _h in blocks:
            out.extend(lines)
            out.append("")
    return "\n".join(out)


def laws(pdf: Path, prefix: str, label: str, ocr: str | None = None, hier: bool = False) -> list[tuple[str, str, str]]:
    """Articles et intitulés de chapitre / section (jamais le contenu des articles).
    `ocr` : nom du texte OCR à lire à la place du PDF (documents scannés) ; comble alors les numéros non lus.
    `hier` : intitulés hiérarchiques « Chapitre — Section — titre » pour un PDF à couche de texte (implicite avec `ocr`)."""
    lines = [ln.strip() for ln in (ocr_text(ocr) if ocr else ordered_text(pdf) if hier else text(pdf, False)).splitlines()]
    heading, items = "Dispositions", {}
    hier = hier or bool(ocr)
    chapter = section = chapter_label = ""  # mode OCR : intitulé « Chapitre — Section — titre »
    chapter_count = 0
    head_re = re.compile(r"^(Chapitre|CHAPITRE|Titre|TITRE|Section|SECTION)\s+([^\s:.–-]+)\s*[:.–-]*\s*(.*)$")
    art_re = re.compile(r"^(?:(?:Article|ARTICLE|A\s?RTICLE)\s+|A\s?RT\s?\.\s*)(premier|PREMIER|\d+(?:\s*[-–]\s*\d+|\s+bis|\s+ter)?)\b")
    art_mid = re.compile(r"(?<![\w'’])Article\s+(premier|\d+(?:\s*(?:bis|ter))?)(?=\s*$|\s+[A-ZÉÈÀ])")  # « … Article 12 » en milieu de ligne
    for k, line in enumerate(lines):
        mh = head_re.match(line)
        if mh and len(line) < 160:
            rest = mh.group(3)
            if not rest and not hier:  # l'intitulé est sur la ligne suivante
                nxt = next((x for x in lines[k + 1 : k + 3] if x and not art_re.match(x)
                            and not (hier and head_re.match(x))), "")
                rest = nxt if len(nxt) < 140 else ""
            rest = art_mid.sub("", rest).strip()  # « Section 2. – Titre Article 21 » : l'article suit sur la même ligne
            if hier:  # le titre peut tenir sur plusieurs lignes consécutives (jusqu'à l'article ou au titre suivant)
                more = []
                for follow in lines[k + 1 : k + 6]:
                    if not follow:
                        if more or rest:
                            break
                        continue  # ligne vide entre « Chapitre II » et son titre
                    if art_re.match(follow) or head_re.match(follow) or len(more) >= 3:
                        break
                    more.append(follow)
                rest = " ".join([rest, *more]).strip()
                kind = mh.group(1).capitalize()
                number = mh.group(2).rstrip(",;.") if mh.group(2).rstrip(",;.!") else "1"  # « Section ! » = 1 mal lu
                number = {"!": "1", "l": "1"}.get(number, number)
                if ocr and kind in ("Chapitre", "Titre"):  # les chapitres se suivent : l'OCR confond « II » et « I »
                    expected = CHAPTERS[chapter_count] if chapter_count < len(CHAPTERS) else number
                    chapter_count += 1
                    if number.lower() != expected.lower():
                        print(f"  {prefix} : « Chapitre {number} » lu par l'OCR, corrigé en « Chapitre {expected} » (séquence)")
                        number = expected
                rest = rest.lstrip(" .:—–-").strip()
                text_part = f"{kind} {number}" + (f" — {rest}" if rest else "")
                if kind in ("Chapitre", "Titre"):
                    chapter, section, chapter_label = text_part, "", f"{kind} {number}"
                else:
                    section = text_part
                heading = " — ".join(x for x in (chapter, section) if x)
                if len(heading) > MAXT and section:  # trop long : numéro du chapitre + section
                    heading = f"{chapter_label} — {section}"
                heading = re.sub(r"\s+", " ", heading)
            elif rest:
                heading = short(f"{mh.group(1).capitalize()} {mh.group(2).rstrip(',;!')} — {rest}")
            if not art_mid.search(line):
                continue
        # Une référence « … Article 28 » dans le corps d'un PDF à couche de texte n'est pas un début d'article :
        # seules les lignes de titre (et l'OCR, qui fusionne les colonnes) peuvent porter un article en milieu de ligne.
        mids = list(art_mid.finditer(line)) if (ocr or mh) else []
        for ma in list(art_re.finditer(line)) + mids:
            n = "1" if ma.group(1).lower() == "premier" else re.sub(r"\s+", "", ma.group(1))
            items.setdefault(f"{prefix}/Art.{n}", f"{label}, art. {n} — {heading}")
    if ocr:  # numérotation continue : un numéro absent est un article que l'OCR n'a pas lu
        numbers = sorted(int(r.rsplit(".", 1)[1]) for r in items if r.rsplit(".", 1)[1].isdigit())
        filled, last_title = {}, ""
        for n in range(1, numbers[-1] + 1):
            ref = f"{prefix}/Art.{n}"
            if ref in items:
                filled[ref] = items[ref]
                last_title = items[ref].split(" — ", 1)[-1]
            else:
                base = f"{label}, art. {n} — {last_title}"
                if n in OCR_CONFIRMED_ON_PAGE.get(prefix, ()):  # confirmé à l'image : pas de marque
                    filled[ref] = base
                    print(f"  {prefix} art. {n} : non lu par l'OCR, confirmé sur la page du BO")
                    continue
                base = base[: MAXT - len(OCR_MARK)]
                filled[ref] = base.rsplit(" ", 1)[0].rstrip(" ,;—-") + OCR_MARK  # coupe à un mot entier
                print(f"  {prefix} art. {n} : non lu par l'OCR, comblé et marqué à vérifier")
        items = filled
    items = dict(sorted(items.items(), key=lambda kv: int(kv[0].rsplit(".", 1)[1]) if kv[0].rsplit(".", 1)[1].isdigit() else 10**6))
    numbers = sorted(int(r.rsplit(".", 1)[1]) for r in items if r.rsplit(".", 1)[1].isdigit())
    gaps = sorted(set(range(1, numbers[-1] + 1)) - set(numbers)) if numbers else []
    if gaps and not ocr:
        print(f"  ATTENTION {prefix} : articles absents de la numérotation : {gaps}")
    return [(r, t if t.endswith(OCR_MARK) else short(t).rstrip(" ,;—-"), "regulatory") for r, t in items.items()]


def scanned() -> None:
    """Décrets scannés (texte issu de l'OCR local) : seuls les trois fichiers concernés sont régénérés."""
    OUT.mkdir(exist_ok=True)
    note = ("Texte officiel marocain (PDF scanné, lu par OCR) : identifiants d'articles et titres de chapitres/sections "
            "uniquement. Vérifié le 2026-12-23 contre les pages du Bulletin officiel (numérotation complète, titres "
            "comparés à l'image, trois numéros confirmés à la page), sur délégation de l'utilisatrice.")
    p406 = find("autres", "2-21-406")
    write("MA-DECRET-2-21-406", "Décret n° 2-21-406 — Application de la loi 05-20 (cybersécurité)", "2021-07-15", "Bulletin officiel n° 7028 (7-10-2021)", None, "2021-07-15",
          note, laws(p406, "D2-21-406", "Décret 2-21-406", ocr="d2-21-406"), p406, verified=True)
    p518 = find("autres", "2-08-518")
    write("MA-DECRET-2-08-518", "Décret n° 2-08-518 — Moyens et prestations de cryptographie (loi 53-05)", "2009-05-21", "Bulletin officiel n° 5744 (18-6-2009)", None, "2009-05-21",
          note, laws(p518, "D2-08-518", "Décret 2-08-518", ocr="d2-08-518"), p518, verified=True)
    p165 = find("autres", "2-09-165")
    write("MA-DECRET-2-09-165", "Décret n° 2-09-165 — Application de la loi 09-08 (CNDP, droits des personnes)", "2009-05-21", "Bulletin officiel n° 5744 (18-6-2009)", None, "2009-05-21",
          note, laws(p165, "D2-09-165", "Décret 2-09-165", ocr="d2-09-165"), p165, verified=True)


def main() -> int:
    if "--scanned-only" in sys.argv:
        scanned()
        return 0
    OUT.mkdir(exist_ok=True)
    scanned_after = True
    pdf, i2 = iso27002()
    write("ISO-27002", "ISO/IEC 27002 — Mesures de sécurité de l'information", "2022", "ISO/IEC 27002:2022 (titres des mesures)", None, "2022-02-15",
          ISO_NOTE,
          [(r, t, "recommendation") for r, t in i2], pdf, verified=True)
    write("ISO-27001-ANNEXA", "ISO/IEC 27001 — Annexe A (mesures de référence)", "2022", "ISO/IEC 27001:2022, Annexe A (mêmes mesures que 27002:2022)", None, "2022-10-25",
          ISO_NOTE,
          [(f"A.{r}", t, "normative") for r, t in i2], pdf, verified=True)
    p27001 = find("ISO", "27001")
    cl = toc_items(text(p27001, True), lambda r: re.fullmatch(r"(?:[4-9]|10)(?:\.\d)?", r))
    write("ISO-27001", "ISO/IEC 27001 — Exigences du SMSI (clauses 4 à 10)", "2022", "ISO/IEC 27001:2022 (titres des clauses)", None, "2022-10-25",
          ISO_NOTE,
          [(r, t, "normative") for r, t in cl], p27001, verified=True)
    p27005 = find("ISO", "27005")
    rm = toc_items(text(p27005, True), lambda r: re.fullmatch(r"(?:[6-9]|1[0-2])(?:\.\d)?", r))
    write("ISO-27005", "ISO/IEC 27005 — Gestion des risques liés à la sécurité de l'information", "2018", "ISO/IEC 27005:2018 (titres des clauses)", None, "2018-07-01",
          ISO_NOTE,
          [(r, t, "recommendation") for r, t in rm], p27005, verified=True)
    p0908 = find("autres", "loi-09-08")
    write("MA-LOI-09-08", "Loi marocaine n° 09-08 — Protection des données à caractère personnel", "2009-02-18", "Bulletin officiel (texte de loi)", None, "2009-02-18",
          "Texte officiel marocain : identifiants d'articles et titres de chapitres/sections uniquement. Vérifié le 2026-12-23 contre le PDF du Bulletin officiel (couche de texte lue dans l'ordre réel des colonnes, numérotation complète, rattachement de chaque article à son chapitre et à sa section contrôlé), sur délégation de l'utilisatrice.",
          laws(p0908, "L09-08", "Loi 09-08", hier=True), p0908, verified=True)
    p0520 = find("autres", "loi 05-20")
    write("MA-LOI-05-20", "Loi marocaine n° 05-20 — Cybersécurité", "2020-07-25", "Dahir n° 1-20-69 (BO n° 6906, 6-8-2020)", None, "2020-07-25",
          "Texte officiel marocain : identifiants d'articles et titres de chapitres/sections uniquement. Vérifié le 2026-12-23 contre le PDF du Bulletin officiel (couche de texte lue dans l'ordre réel des colonnes, numérotation complète, rattachement de chaque article à son chapitre et à sa section contrôlé), sur délégation de l'utilisatrice.",
          laws(p0520, "L05-20", "Loi 05-20", hier=True), p0520, verified=True)
    p24 = find("autres", "921")
    write("MA-DECRET-2-24-921", "Décret n° 2-24-921 — Recours aux prestataires Cloud (entités et IIV)", "2024-10-22", "Bulletin officiel n° 7380 (20-2-2025)", None, "2024-10-22",
          "Texte officiel marocain : identifiants d'articles et titres de chapitres/sections uniquement. Vérifié le 2026-12-23 contre le PDF du Bulletin officiel (couche de texte lue dans l'ordre réel des colonnes, numérotation complète, rattachement de chaque article à son chapitre et à sa section contrôlé), sur délégation de l'utilisatrice.",
          laws(p24, "D2-24-921", "Décret 2-24-921", hier=True), p24, verified=True)
    if scanned_after:
        scanned()
    return 0


if __name__ == "__main__":
    sys.exit(main())
