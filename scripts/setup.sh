#!/usr/bin/env bash
# Linux/macOS/WSL setup. Then run scripts/smoke.sh to verify, or start the three services manually (see START_HERE.md).
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
(cd "$root/contracts" && npm ci)
(cd "$root/backend" && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt)
(cd "$root/frontend" && npm ci && [ -f .env.local ] || cp "$root/frontend/.env.example" "$root/frontend/.env.local")
[ -f "$root/.env" ] || cp "$root/.env.example" "$root/.env"
echo "Setup complete."
