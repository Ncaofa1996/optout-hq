#!/usr/bin/env bash
# Start OptOutHQ on http://127.0.0.1:8787 (pass --port N to change).
set -euo pipefail
cd "$(dirname "$0")"
exec python3 app.py "$@"
