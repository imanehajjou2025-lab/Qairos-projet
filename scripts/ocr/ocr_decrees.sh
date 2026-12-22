#!/bin/sh
# OCR local des trois décrets marocains scannés (aucun envoi de document). À lancer depuis la racine du dépôt :
#   docker build -t qairos-ocr scripts/ocr
#   docker run --rm -v "$PWD/knowledge_sources/autres:/in:ro" -v "$PWD/validation/ocr:/out" -v "$PWD/scripts/ocr:/s:ro" qairos-ocr sh /s/ocr_decrees.sh
set -e
for pair in "Decret  2-21-406 .pdf|d2-21-406" "Decret 2-08-518 .pdf|d2-08-518" "Decret 2-09-165 loi 09-08 .pdf|d2-09-165"; do
  f="/in/${pair%%|*}"; n="${pair##*|}"; mkdir -p "/tmp/$n"
  pdftoppm -r 300 -gray -png "$f" "/tmp/$n/p"
  : > "/out/$n.psm3.txt"
  for img in /tmp/$n/p-*.png; do
    echo "=== PAGE $(basename "$img" .png) ===" >> "/out/$n.psm3.txt"
    tesseract "$img" - -l fra --psm 3 2>/dev/null >> "/out/$n.psm3.txt"
  done
  echo "$n : $(wc -c < "/out/$n.psm3.txt") octets"
done
