#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LAN_DEMO_IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)"
if [[ -z "$LAN_DEMO_IP" ]]; then
  LAN_DEMO_IP="$(ifconfig en0 2>/dev/null | awk '$1 == "inet" { print $2; exit }')"
fi
if [[ -z "$LAN_DEMO_IP" ]]; then
  LAN_DEMO_IP="$(ifconfig en1 2>/dev/null | awk '$1 == "inet" { print $2; exit }')"
fi

find_free_port() {
  local candidate
  for candidate in "$@"; do
    if ! lsof -nP -iTCP:"$candidate" -sTCP:LISTEN >/dev/null 2>&1; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done
  return 1
}

if [[ -z "$LAN_DEMO_IP" ]]; then
  echo "Could not find a Wi-Fi/LAN IP address. Connect to the same Wi-Fi as your teammates and try again."
  exit 1
fi

if [[ ! -x "$PROJECT_ROOT/backend/.venv/bin/python" ]]; then
  echo "Backend virtual environment is missing. Create backend/.venv and install backend/requirements.txt first."
  exit 1
fi

if [[ ! -d "$PROJECT_ROOT/frontend/node_modules" ]]; then
  echo "Frontend dependencies are missing. Run npm ci in frontend/ first."
  exit 1
fi

LAN_DEMO_BACKEND_PORT="$(find_free_port {8001..8100})" || {
  echo "No free backend port found between 8001 and 8100."
  exit 1
}
LAN_DEMO_FRONTEND_PORT="$(find_free_port {5177..5250})" || {
  echo "No free frontend port found between 5177 and 5250."
  exit 1
}

LAN_DEMO_ORIGIN="http://${LAN_DEMO_IP}:${LAN_DEMO_FRONTEND_PORT}"
LAN_DEMO_ALLOWED_ORIGINS="${LAN_DEMO_ORIGIN},http://127.0.0.1:${LAN_DEMO_FRONTEND_PORT},http://localhost:${LAN_DEMO_FRONTEND_PORT}"
LAN_DEMO_API_TARGET="http://127.0.0.1:${LAN_DEMO_BACKEND_PORT}"
LAN_DEMO_DYLD_LIBRARY_PATH="$("$PROJECT_ROOT/backend/.venv/bin/python" -c 'import importlib.util; from pathlib import Path; roots=[]; [(roots.extend([Path(spec.origin).parent / name for name in names]) if spec and spec.origin else None) for module, names in (("torch", ("lib",)), ("sklearn", (".dylibs",))) for spec in [importlib.util.find_spec(module)]]; print(":".join(str(path) for path in roots if path.is_dir()))')"
if [[ -n "${DYLD_LIBRARY_PATH:-}" ]]; then
  LAN_DEMO_DYLD_LIBRARY_PATH="${LAN_DEMO_DYLD_LIBRARY_PATH:+${LAN_DEMO_DYLD_LIBRARY_PATH}:}${DYLD_LIBRARY_PATH}"
fi
mkdir -p "$PROJECT_ROOT/backend/data"

cleanup() {
  if [[ -n "${LAN_DEMO_FRONTEND_PID:-}" ]]; then kill "$LAN_DEMO_FRONTEND_PID" 2>/dev/null || true; fi
  if [[ -n "${LAN_DEMO_BACKEND_PID:-}" ]]; then kill "$LAN_DEMO_BACKEND_PID" 2>/dev/null || true; fi
}
trap cleanup EXIT INT TERM

(
  cd "$PROJECT_ROOT/backend"
  HYPERFLOW_WS_ALLOWED_ORIGINS="$LAN_DEMO_ALLOWED_ORIGINS" \
  HYPERFLOW_LIVE_COLLAB_ALLOWED_ORIGINS="$LAN_DEMO_ALLOWED_ORIGINS" \
  HYPERFLOW_TRUST_LOCAL_CONTRACTS=1 \
  HYPERFLOW_DATABASE_PATH="$PROJECT_ROOT/backend/data/debugging.sqlite3" \
  HYPERFLOW_EXPERIMENTS_DB="$PROJECT_ROOT/backend/data/experiments.sqlite3" \
  HYPERFLOW_TUNING_DB="$PROJECT_ROOT/backend/data/tuning.sqlite3" \
  HYPERFLOW_LIVE_COLLAB_DB="$PROJECT_ROOT/backend/data/live-collaboration.sqlite3" \
  DYLD_LIBRARY_PATH="$LAN_DEMO_DYLD_LIBRARY_PATH" \
  ./.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port "$LAN_DEMO_BACKEND_PORT"
) &
LAN_DEMO_BACKEND_PID=$!

for _ in {1..90}; do
  if curl --silent --fail "${LAN_DEMO_API_TARGET}/" >/dev/null; then break; fi
  if ! kill -0 "$LAN_DEMO_BACKEND_PID" 2>/dev/null; then
    echo "FastAPI exited before becoming ready on port ${LAN_DEMO_BACKEND_PORT}. Check backend dependencies and terminal output."
    exit 1
  fi
  sleep 1
done
if ! curl --silent --fail "${LAN_DEMO_API_TARGET}/" >/dev/null; then
  echo "FastAPI did not become ready within 90 seconds on port ${LAN_DEMO_BACKEND_PORT}. Check backend dependencies and terminal output."
  exit 1
fi

(
  cd "$PROJECT_ROOT/frontend"
  HYPERFLOW_DEV_API_TARGET="$LAN_DEMO_API_TARGET" env -u VITE_API_BASE_URL npm run dev -- --configLoader runner --host 0.0.0.0 --port "$LAN_DEMO_FRONTEND_PORT" --strictPort
) &
LAN_DEMO_FRONTEND_PID=$!

echo "HyperFlow is available to devices on this Wi-Fi at: ${LAN_DEMO_ORIGIN}"
echo "Open that URL on your Mac, create a live room, then share its invite link with teammates on the same Wi-Fi."
echo "LAN demo backend port: ${LAN_DEMO_BACKEND_PORT}; frontend port: ${LAN_DEMO_FRONTEND_PORT}."
echo "This does not make HyperFlow reachable from outside this local network. Keep this terminal open; press Ctrl+C to stop both services."

wait "$LAN_DEMO_FRONTEND_PID"
