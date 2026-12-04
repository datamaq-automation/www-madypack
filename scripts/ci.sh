#!/usr/bin/env bash
# CI local de www-madypack: formato, lint, tipos y tests del backend.
# Sale con 0 solo si todo pasa. No hace push, no toca el VPS y no deja caché en el repo.
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ"
# shellcheck source=scripts/lib/venv.sh
source "$RAIZ/scripts/lib/venv.sh"
exigir_python
preparar_venv "$RAIZ/backend/requirements-dev.txt"

if command -v shellcheck >/dev/null 2>&1; then
  echo "== shellcheck"
  # Solo fallan los avisos de severidad warning o error. Los de nivel info y style cambian entre
  # versiones de shellcheck (GitHub trae una más nueva que la local): un aviso nuevo no debe romper
  # el CI sin motivo de seguridad. Los avisos reales siguen rompiendo el CI.
  shellcheck -x -S warning run.sh scripts/ci.sh scripts/lib/venv.sh scripts/regenerar-requisitos.sh scripts/desplegar-staging.sh scripts/desplegar-produccion.sh scripts/verificar-instalador.sh scripts/verificar-sitio.sh deploy/instalar.sh deploy/wrapper-ssh.sh
else
  echo "== shellcheck: no instalado, se omite (en GitHub Actions sí está)"
fi

PY="$RAIZ/backend/.venv/bin/python"
export PYTHONDONTWRITEBYTECODE=1
cd "$RAIZ/backend"

echo "== ruff check"
"$PY" -m ruff check --no-cache .
echo "== ruff format --check"
"$PY" -m ruff format --check --no-cache .
echo "== mypy"
"$PY" -m mypy --cache-dir=/dev/null
echo "== pytest (entorno aislado, con cobertura y umbral mínimo de pyproject.toml)"
# El archivo de datos de cobertura va a un directorio temporal: el CI no deja nada en el repo.
COV_DIR="$(mktemp -d)"
trap 'rm -rf "$COV_DIR"' EXIT
mkdir "$COV_DIR/home"
# La suite corre con el entorno vacío (env -i): solo PATH (para node, age, git), un HOME temporal y
# lo mínimo de Python. Sin variables del usuario y, por backend/tests/conftest.py, sin backend/.env:
# un test que dependa de ellos falla acá igual que en un checkout limpio. Si agregás una variable,
# sumala también a PERMITIDAS en backend/tests/test_aislamiento.py.
env -i PATH="$PATH" HOME="$COV_DIR/home" LANG=C.UTF-8 LC_ALL=C.UTF-8 \
  PYTHONDONTWRITEBYTECODE=1 MADY_CI_AISLADO=1 COVERAGE_FILE="$COV_DIR/.coverage" \
  "$PY" -m pytest -q -n auto --cov --cov-report=
COVERAGE_FILE="$COV_DIR/.coverage" "$PY" -m coverage report
echo "== eslint (JavaScript del sitio; solo desarrollo, ver docs/frontend-lint.md)"
if command -v node >/dev/null 2>&1 && [ -x "$RAIZ/node_modules/.bin/eslint" ]; then
  (cd "$RAIZ" && node_modules/.bin/eslint frontend/assets/js)
else
  echo "   omitido: falta Node 20+ o 'npm ci' en la raíz (ver docs/frontend-lint.md)"
fi
echo "== peso de la portada (informe, sin topes ni falla; #247)"
(cd "$RAIZ/backend" && "$PY" -m tools.peso_portada)
echo "== CI local OK"
