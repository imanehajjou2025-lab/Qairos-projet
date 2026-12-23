"""Planches de contrôle visuel : découpe, dans les pages scannées, les lignes « Chapitre … / Section … » et leurs
titres, pour les comparer à l'œil aux intitulés des référentiels. Usage (dans l'image qairos-ocr) :
    pip install -q pillow && python scripts/ocr/heading_sheets.py /in /out
"""
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image

SRC, OUT = Path(sys.argv[1]), Path(sys.argv[2])
DECREES = {"d2-21-406": "Decret  2-21-406 .pdf", "d2-08-518": "Decret 2-08-518 .pdf", "d2-09-165": "Decret 2-09-165 loi 09-08 .pdf"}
HEAD = re.compile(r"^(chapitre|section|titre)\b", re.I)

for key, pdf in DECREES.items():
    work = Path("/tmp") / key
    work.mkdir(exist_ok=True)
    subprocess.run(["pdftoppm", "-r", "200", "-gray", "-png", str(SRC / pdf), str(work / "p")], check=True)
    crops = []
    for img in sorted(work.glob("p-*.png")):
        tsv = subprocess.run(["tesseract", str(img), "-", "-l", "fra", "--psm", "3", "tsv"], capture_output=True, text=True).stdout
        lines: dict[tuple, list] = {}
        for row in tsv.splitlines()[1:]:
            c = row.split("\t")
            if len(c) < 12 or not c[11].strip():
                continue
            lines.setdefault((c[2], c[3], c[4]), []).append((int(c[6]), int(c[7]), int(c[8]), int(c[9]), c[11]))
        im = Image.open(img)
        for (_, _, _), words in lines.items():
            if not HEAD.match(words[0][4]):
                continue
            x0, y0 = min(w[0] for w in words), min(w[1] for w in words)
            h = max(w[3] for w in words)
            x1 = min(im.width, max(w[0] + w[2] for w in words) + 700)
            crop = im.crop((max(0, x0 - 20), max(0, y0 - 10), min(im.width, x1), min(im.height, y0 + h * 4 + 20)))
            crops.append((img.stem, crop.convert("RGB")))
    W = max((c.width for _, c in crops), default=100)
    sheet = Image.new("RGB", (W, sum(c.height + 6 for _, c in crops) or 10), "white")
    y = 0
    for _, c in crops:
        sheet.paste(c, (0, y)); y += c.height + 6
    sheet.save(OUT / f"planche-{key}.png")
    print(key, len(crops), "titres découpés,", sheet.size)
