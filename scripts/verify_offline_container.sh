#!/usr/bin/env bash
# Deterministic Dark Factory Disqualifier Guard #3:
# Builds the service from a clean Docker context (--no-cache) and verifies it
# starts cleanly inside an isolated container with --network none.
#
# Usage:
#   ./scripts/verify_offline_container.sh [build_dir] [optional_smoke_cmd]
# Example:
#   ./scripts/verify_offline_container.sh . "curl -sf http://127.0.0.1:8000/health"

set -euo pipefail

BUILD_DIR="${1:-.}"
SMOKE_CMD="${2:-}"
IMAGE_TAG="dark-factory-offline-check:$(date +%s)"
CONTAINER_NAME="df-offline-check-$$"

cleanup() {
  docker rm -f "$CONTAINER_NAME" >/dev/null 2>&1 || true
}
trap cleanup EXIT

if [[ ! -f "$BUILD_DIR/Dockerfile" ]]; then
  echo "[FAIL] No Dockerfile found in '$BUILD_DIR'. A clean container build is mandatory." >&2
  exit 1
fi

echo "[1/3] Building clean Docker image (--no-cache) from $BUILD_DIR..."
docker build --no-cache -t "$IMAGE_TAG" "$BUILD_DIR"

echo "[2/3] Starting container with --network none (zero outbound internet)..."
docker run -d --name "$CONTAINER_NAME" --network none "$IMAGE_TAG" >/dev/null
sleep 3

STATE="$(docker inspect -f '{{.State.Running}}' "$CONTAINER_NAME" 2>/dev/null || echo false)"
if [[ "$STATE" != "true" ]]; then
  echo "[FAIL] Container exited immediately under --network none. Logs:" >&2
  docker logs "$CONTAINER_NAME" >&2 || true
  exit 1
fi
echo "[OK] Container is running cleanly with --network none."

if [[ -n "$SMOKE_CMD" ]]; then
  echo "[3/3] Running in-container offline smoke check: $SMOKE_CMD"
  docker exec "$CONTAINER_NAME" sh -c "$SMOKE_CMD"
  echo "[OK] Offline smoke check passed."
else
  echo "[3/3] No custom smoke command supplied; showing startup logs:"
  docker logs "$CONTAINER_NAME" | tail -n 20
fi

echo "[PASS] Clean offline container verification succeeded ($IMAGE_TAG)."
