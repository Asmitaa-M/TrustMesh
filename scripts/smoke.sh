#!/usr/bin/env bash
# Full-stack verification (Linux/macOS/WSL): starts chain + API (+ web), runs the ethers.js end-to-end smoke test, then stops everything.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PIDS=()
cleanup() { for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null; done; wait 2>/dev/null; }
trap cleanup EXIT

wait_for() { for _ in $(seq 1 60); do curl -s -m 2 "$1" >/dev/null 2>&1 && return 0; sleep 1; done; echo "Timed out waiting for $1"; return 1; }

echo "== chain =="
(cd "$ROOT/contracts" && npx hardhat node >/tmp/tm-hh.log 2>&1) & PIDS+=($!)
for _ in $(seq 1 40); do (echo > /dev/tcp/127.0.0.1/8545) 2>/dev/null && break; sleep 0.5; done
(cd "$ROOT/contracts" && npx hardhat run scripts/deploy.js --network localhost >/tmp/tm-deploy.log 2>&1) || { cat /tmp/tm-deploy.log; exit 1; }
echo "contracts deployed"

echo "== api =="
rm -rf "$ROOT/backend/data"
(cd "$ROOT/backend" && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 >/tmp/tm-api.log 2>&1) & PIDS+=($!)
wait_for http://127.0.0.1:8000/api/health || { tail -20 /tmp/tm-api.log; exit 1; }

if [ -d "$ROOT/frontend/.next" ]; then
  echo "== web =="
  (cd "$ROOT/frontend" && NEXT_TELEMETRY_DISABLED=1 npx next start -p 3000 >/tmp/tm-web.log 2>&1) & PIDS+=($!)
  wait_for http://127.0.0.1:3000/ || { tail -20 /tmp/tm-web.log; exit 1; }
  for p in / /dashboard /agents /agents/x /credentials /verify /permissions /interact /risk /approvals /revocation /audit /settings /lab /identity; do
    code=$(curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:3000$p"); printf "page %-14s %s\n" "$p" "$code"; [ "$code" = "200" ] || echo "  (non-200)"
  done
fi

echo "== end-to-end =="
(cd "$ROOT/frontend" && node scripts/e2e-smoke.mjs http://127.0.0.1:8000)
