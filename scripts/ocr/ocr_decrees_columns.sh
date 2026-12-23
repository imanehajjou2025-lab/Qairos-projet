#!/bin/sh
# OCR des décrets scannés en lisant chaque COLONNE séparément (le Bulletin officiel est en deux colonnes ;
# un OCR de la page entière mélange les lignes des deux colonnes). Local, sans envoi de document.
#   docker run --rm -v "$PWD/knowledge_sources/autres:/in:ro" -v "$PWD/validation/ocr:/out" -v "$PWD/scripts/ocr:/s:ro" qairos-ocr sh /s/ocr_decrees_columns.sh
set -e
DPI=300
for pair in "Decret  2-21-406 .pdf|d2-21-406" "Decret 2-08-518 .pdf|d2-08-518" "Decret 2-09-165 loi 09-08 .pdf|d2-09-165"; do
  f="/in/${pair%%|*}"; n="${pair##*|}"; mkdir -p "/tmp/$n"
  pages=$(pdfinfo "$f" | awk '/^Pages:/ {print $2}')
  : > "/out/$n.cols.txt"
  p=1
  while [ "$p" -le "$pages" ]; do
    size=$(pdfinfo -f "$p" -l "$p" "$f" | awk '/Page.*size:/ {print $4, $6}')
    w=$(echo "$size" | awk -v d=$DPI '{printf "%d", $1*d/72}'); h=$(echo "$size" | awk -v d=$DPI '{printf "%d", $2*d/72}')
    half=$((w/2))
    echo "=== PAGE p-$p ===" >> "/out/$n.cols.txt"
    for col in 0 1; do
      pdftoppm -r $DPI -gray -png -f "$p" -l "$p" -x $((col*half)) -y 0 -W "$half" -H "$h" "$f" "/tmp/$n/c$col"
      img=$(ls /tmp/$n/c$col-*.png | head -1)
      tesseract "$img" - -l fra --psm 4 2>/dev/null >> "/out/$n.cols.txt"
      rm -f /tmp/$n/c$col-*.png
    done
    p=$((p+1))
  done
  echo "$n : $(wc -c < "/out/$n.cols.txt") octets"
done
