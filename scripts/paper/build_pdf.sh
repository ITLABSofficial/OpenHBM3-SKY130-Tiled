#!/bin/bash
# Build EN and TR publication PDFs from Markdown via pandoc (GFM + MathML) + Chromium headless:
#   bash scripts/paper/build_pdf.sh [en|tr|both]
set -euo pipefail
cd "$(dirname "$0")/../.."

MODE=${1:-both}
mkdir -p docs/paper

build_one() {
  local MD=$1
  local OUT=$2
  local TITLE=$3
  local H="docs/paper/.tmp_$(basename "$OUT" .pdf).html"
  pandoc "$MD" -f gfm+tex_math_dollars -t html5 -s --math-method=mathml \
    --metadata title="$TITLE" \
    --css scripts/paper/paper.css --embed-resources --resource-path=docs -o "$H"
  CHROME=/usr/lib/chromium/chromium
  [ -x "$CHROME" ] || CHROME=chromium
  "$CHROME" --headless=new --disable-gpu --no-sandbox --no-pdf-header-footer \
    --print-to-pdf="$OUT" "file://$(realpath "$H")" 2>/dev/null
  rm -f "$H"
  echo "wrote $OUT ($(du -h "$OUT" | awk '{print $1}'))"
}

if [ "$MODE" = "en" ] || [ "$MODE" = "both" ]; then
  build_one "docs/PAPER_SKY130_TILED.md" "docs/paper/PAPER_SKY130_TILED.pdf" \
    "OpenHBM3-Tiled: A Modular Multi-Tile HBM3-Protocol 1T1C DRAM Architecture in SkyWater 130 nm CMOS"
fi

if [ "$MODE" = "tr" ] || [ "$MODE" = "both" ]; then
  build_one "docs/PAPER_SKY130_TILED_TR.md" "docs/paper/PAPER_SKY130_TILED_TR.pdf" \
    "OpenHBM3-Tiled: SkyWater 130 nm CMOS Sürecinde Modüler Çoklu-Tile HBM3-Protokollü 1T1C DRAM Mimarisi"
fi
