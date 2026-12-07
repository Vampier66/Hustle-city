#!/usr/bin/env bash
# Startet den Kantenwerk-Wachstumsbot auf http://localhost:8000
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
echo "Kantenwerk-Bot läuft auf http://localhost:8000  (Stoppen: Strg+C)"
exec .venv/bin/uvicorn app:app --port "${PORT:-8000}"
