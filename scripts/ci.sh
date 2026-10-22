#!/usr/bin/env bash
# CI local de www-madypack: formato, lint, tipos y tests del backend.
# Sale con 0 solo si todo pasa. No hace push, no toca el VPS y no deja caché en el repo.
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ"
# shellcheck source=lib/venv.sh
source "$RAIZ/scripts/lib/venv.sh"
exigir_python
preparar_venv "$RAIZ/backend/requirements-dev.txt"

PY="$RAIZ/backend/.venv/bin/python"
export PYTHONDONTWRITEBYTECODE=1
cd "$RAIZ/backend"

echo "== ruff check"
"$PY" -m ruff check --no-cache .
echo "== ruff format --check"
"$PY" -m ruff format --check --no-cache .
echo "== mypy"
"$PY" -m mypy --cache-dir=/dev/null
echo "== pytest"
"$PY" -m pytest -q
echo "== CI local OK"
