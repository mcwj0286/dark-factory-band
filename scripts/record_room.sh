#!/usr/bin/env bash
# Records the local X11 desktop (for BAND Desktop room capture) via ffmpeg.
# Dark Factory Disqualifier Guard #2: Demo video (<=5 min) MUST include a
# recording of the BAND Desktop room that produced your solution.
#
# Usage:
#   ./scripts/record_room.sh [output_name]
# Press 'q' or Ctrl-C to stop cleanly.

set -euo pipefail

OUT_DIR="$(cd "$(dirname "$0")/.." && pwd)/recordings"
mkdir -p "$OUT_DIR"
STAMP="$(date +%Y%m%d-%H%M%S)"
NAME="${1:-band-room-${STAMP}}"
OUT_FILE="${OUT_DIR}/${NAME}.mp4"
DISP="${DISPLAY:-:0}"

RES="$(xdpyinfo 2>/dev/null | awk '/dimensions:/ {print $2}' || echo '1920x1080')"
echo "[REC] Recording display ${DISP} (${RES}) at 15fps -> ${OUT_FILE}"
echo "[REC] Press 'q' in this terminal when the BAND room run finishes."

ffmpeg -y -f x11grab -framerate 15 -video_size "$RES" -i "$DISP" \
  -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p \
  "$OUT_FILE"
