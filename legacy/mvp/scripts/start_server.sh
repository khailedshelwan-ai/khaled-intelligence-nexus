#!/usr/bin/env bash
# Start the platform in the background. Usage: scripts/start_server.sh [port]
set -euo pipefail
cd "$(dirname "$0")/.."
PORT="${1:-8077}"
mkdir -p data
if [ -f data/server.pid ] && kill -0 "$(cat data/server.pid)" 2>/dev/null; then
  echo "stopping previous instance pid $(cat data/server.pid)"; kill "$(cat data/server.pid)"; sleep 2
fi
nohup setsid .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --workers 1 > data/server.log 2>&1 < /dev/null &
echo $! > data/server.pid
echo "started pid $(cat data/server.pid) on port $PORT (log: data/server.log)"
