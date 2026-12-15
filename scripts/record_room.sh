#!/usr/bin/env bash
# Records the local X11 desktop (for BAND Desktop room capture) via ffmpeg.
# Dark Factory Disqualifier Guard #2: Demo video (<=5 min) MUST include a
# recording of the BAND Desktop room that produced your solution.
#
# Usage:
#   ./scripts/record_room.sh [output_name] [duration_sec]
# Press 'q' or Ctrl-C to stop cleanly (or supply duration_sec for fixed-length capture).

set -euo pipefail

OUT_DIR="$(cd "$(dirname "$0")/.." && pwd)/recordings"
mkdir -p "$OUT_DIR"
STAMP="$(date +%Y%m%d-%H%M%S)"
NAME="${1:-band-room-${STAMP}}"
DURATION="${2:-}"
OUT_FILE="${OUT_DIR}/${NAME}.mp4"
DISP="${DISPLAY:-:0}"

RES="$(xdpyinfo 2>/dev/null | awk '/dimensions:/ {print $2}' || echo '1920x1080')"
echo "[REC] Recording display ${DISP} (${RES}) at 15fps -> ${OUT_FILE}"

FFMPEG_ARGS=(
  -y -f x11grab -framerate 15 -video_size "$RES" -i "$DISP"
)
if [[ -n "$DURATION" ]]; then
  echo "[REC] Fixed capture duration: ${DURATION}s"
  FFMPEG_ARGS+=(-t "$DURATION")
else
  echo "[REC] Press 'q' in this terminal when the BAND room run finishes."
fi

ffmpeg "${FFMPEG_ARGS[@]}" \
  -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p \
  -movflags +faststart \
  "$OUT_FILE"
