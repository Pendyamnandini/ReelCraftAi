#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
if [ ! -f frontend/dist/index.html ] || [ ! -x .venv/bin/python ]; then
    printf '%s\n' 'Run sh setup.sh before starting ReelCraft AI.' >&2
    exit 1
fi
exec .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
