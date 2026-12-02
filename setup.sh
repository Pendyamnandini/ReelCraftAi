#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
test -x .venv/bin/python || python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
if [ "${1:-}" = "--ai" ]; then
    .venv/bin/python -m pip install -r backend/requirements-ai.txt
fi
npm --prefix frontend ci
npm --prefix frontend run build
test -f .env || cp .env.example .env
