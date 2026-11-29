#!/usr/bin/env bash
# OCR one Mansi PDF volume into TEI XML.
# usage: ocr_volume.sh <pdf> <outdir> [workers] [chunk]
# Writes <outdir>/<voltag>.tei.xml and <outdir>/<voltag>.stats.json, plus a log line.
set -uo pipefail
PDF="$(realpath "$1")"
OUT_DIR="$2"
WORKERS="${3:-12}"
CHUNK="${4:-40}"
WORK="${MANSI_WORK:-$HOME/.hermes/cache/scratch/mansi_work}"
PY="$HOME/.hermes/scripts/mansi_tei/hocr2tei.py"
export OMP_THREAD_LIMIT=1

base="$(basename "$PDF" .pdf)"
# Volume tag, e.g. Vol_001 -> vol_001 ; Rerum_Conspectus has no volume number.
voltag="$(printf '%s' "$base" | grep -oiE 'Vol_[0-9]+' | head -1 | tr 'A-Z' 'a-z')"
# Multi-part volumes share a volume number (17(1)/(2), 36(1)/(2)/(3)); keep the
# part number in the slug or the second part is silently skipped as "already done".
part="$(printf '%s' "$base" | grep -oE '\([0-9]+\)' | head -1 | tr -d '()')"
[ -n "$voltag" ] && [ -n "$part" ] && voltag="${voltag}_p${part}"
[ -n "$voltag" ] || voltag="conspectus_$(printf '%s' "$base" | grep -oiE 'Ratione_[A-Za-z]+' | head -1 | tr 'A-Z' 'a-z')"
[ -n "$voltag" ] || voltag="volume_$(printf '%s' "$base" | md5sum | cut -c1-8)"

pages=$(pdfinfo "$PDF" 2>/dev/null | awk '/^Pages:/{print $2}')
title=$(pdfinfo "$PDF" 2>/dev/null | sed -n 's/^Title:[[:space:]]*//p')
[ -n "$title" ] || title="Sacrorum Conciliorum Nova et Amplissima Collectio"
volnum=$(printf '%s' "$base" | grep -oiE 'Vol_([0-9]+)' | grep -oE '[0-9]+' | head -1)
[ -n "$volnum" ] || volnum="$voltag"

rm -rf "$WORK/$voltag.hocr"
mkdir -p "$WORK/$voltag.hocr" "$OUT_DIR"
: > "$WORK/$voltag.list"

start=1
while [ "$start" -le "$pages" ]; do
  end=$(( start + CHUNK - 1 )); [ "$end" -gt "$pages" ] && end="$pages"
  cd "$WORK" || exit 1
  rm -f pg-*.png
  pdftoppm -f "$start" -l "$end" -r 300 -gray -png "$PDF" pg 2>/dev/null
  # normalise page numbering (pdftoppm pads by total pages, not by chunk)
  for f in pg-*.png; do
    [ -f "$f" ] || continue
    num=$(printf '%s' "$f" | sed -E 's/^pg-0*([0-9]+)\.png$/\1/')
    [ "$f" = "pg-$(printf '%04d' "$num").png" ] || mv -f "$f" "pg-$(printf '%04d' "$num").png"
  done
  ls pg-*.png 2>/dev/null | xargs -r -P "$WORKERS" -I{} \
    sh -c 'tesseract "$1" "$2/$(basename "$1" .png)" -l lat --psm 3 hocr 2>/dev/null' _ {} "$WORK/$voltag.hocr"
  for f in "$WORK/$voltag.hocr"/pg-*.hocr; do
    [ -f "$f" ] || continue
    b=$(basename "$f")
    num=$(printf '%s' "$b" | sed -E 's/^pg-0*([0-9]+)\.hocr$/\1/')
    [ "$b" = "pg-$(printf '%04d' "$num").hocr" ] || mv -f "$f" "$(dirname "$f")/pg-$(printf '%04d' "$num").hocr"
  done
  # append hOCR files for this chunk in page order
  for p in $(seq "$start" "$end"); do
    f=$(printf '%s/%s.hocr/pg-%04d.hocr' "$WORK" "$voltag" "$p")
    [ -f "$f" ] && printf '%s\n' "$f" >> "$WORK/$voltag.list"
  done
  rm -f pg-*.png
  echo "[$voltag] pages $start-$end/$pages done $(date -u +%H:%M:%S)"
  start=$(( end + 1 ))
done

python3 - "$PDF" "$OUT_DIR" "$voltag" "$volnum" "$title" "$pages" "$WORK" <<'PY'
import json, os, sys
pdf, out_dir, voltag, volnum, title, pages, work = sys.argv[1:8]
holes = [l.strip() for l in open(os.path.join(work, voltag + ".list")) if l.strip()]
meta = {
    "xmlid": "mansi-" + voltag.replace("_", "-"),
    "title": "Sacrorum Conciliorum Nova et Amplissima Collectio, vol. %s" % volnum
             if volnum.isdigit() else title,
    "author": "Johannes Dominicus Mansi",
    "pdf": os.path.basename(pdf),
    "pdffile": os.path.basename(pdf),
    "pages": len(holes),
    "vol": volnum,
    "facs_pattern": "%s_p%04d.png" % (voltag, 0),
}
meta["facs_pattern"] = voltag + "_p%04d.png"
cfg = {
    "volume_id": voltag,
    "hocr_files": holes,
    "meta": meta,
    "out_path": os.path.join(out_dir, voltag + ".tei.xml"),
}
cfg_path = os.path.join(work, voltag + ".cfg.json")
json.dump(cfg, open(cfg_path, "w"))
print(cfg_path)
PY

cfg_path=$(python3 -c "import sys;print('$WORK/$voltag.cfg.json')")
stats=$(python3 "$PY" "$cfg_path")
printf '%s\n' "$stats" > "$OUT_DIR/$voltag.stats.json"
echo "[$voltag] TEI -> $OUT_DIR/$voltag.tei.xml $stats"
rm -rf "$WORK/$voltag.hocr" "$WORK/$voltag.list" "$WORK/$voltag.cfg.json"