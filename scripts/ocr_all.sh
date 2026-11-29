#!/usr/bin/env bash
# OCR every Mansi PDF in /mnt/d/MANSI into TEI, skipping volumes already done.
# Resumable: re-running continues with whatever has no .tei.xml yet.
set -uo pipefail
SRC="${SRC:-/mnt/d/MANSI}"
OUT="${OUT:-/mnt/d/MANSI/TEI}"
WORKERS="${WORKERS:-24}"
CHUNK="${CHUNK:-60}"
LOG="$OUT/ocr.log"
mkdir -p "$OUT"
cd "$SRC" || exit 1

say() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$*" | tee -a "$LOG"; }

total=$(ls -1 *.pdf 2>/dev/null | wc -l)
done_before=$(ls -1 "$OUT"/*.tei.xml 2>/dev/null | wc -l)
say "START volumes=$total already_done=$done_before workers=$WORKERS"

n=0
for pdf in *.pdf; do
  n=$((n + 1))
  # cheap skip: same slug rule as ocr_volume.sh, including the part number
  vol=$(printf '%s' "$pdf" | grep -oiE 'Vol_([0-9]+)' | grep -oE '[0-9]+' | head -1)
  part=$(printf '%s' "$pdf" | grep -oE '\([0-9]+\)' | head -1 | tr -d '()')
  if [ -n "$vol" ]; then
    slug="vol_$vol"
    [ -n "$part" ] && slug="${slug}_p${part}"
    existing=$(ls "$OUT"/"$slug".tei.xml 2>/dev/null)
  else
    existing=""
  fi
  if [ -n "$existing" ] && grep -q '<lb/>' "$existing" 2>/dev/null; then
    say "SKIP $n/$total ${slug:-conspectus} (already transcribed)"
    continue
  fi
  t0=$(date +%s)
  out=$(~/.hermes/scripts/mansi_tei/ocr_volume.sh "$pdf" "$OUT" "$WORKERS" "$CHUNK" 2>&1 | grep -E '^\[|TEI ->')
  rc=$?
  t1=$(date +%s)
  say "VOL $n/$total ${slug:-conspectus} rc=$rc secs=$((t1 - t0)) $(printf '%s' "$out" | grep -oE '\{.*\}' | tail -1)"
  printf '%s\n' "$out" | grep -E '^\[.*pages' | tail -1 | sed 's/^/    /' | tee -a "$LOG"
done

say "DONE volumes_written=$(ls -1 "$OUT"/*.tei.xml 2>/dev/null | wc -l)"