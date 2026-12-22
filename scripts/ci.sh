#!/usr/bin/env bash
# scripts/ci.sh
# CI local de www-madypack: formato, lint, tipos y tests del backend.
# Opciones: --rapido (solo la revision de scripts, ruff y mypy; para el hook pre-push). Variable CI_ESTRICTO=1:
# omitir esa revision de scripts o eslint es un error (scripts/pre-merge.sh); por defecto se omiten con aviso.
# Sale con 0 solo si todo pasa. No hace push, no toca el VPS y no deja caché en el repo.
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ"
# shellcheck source=scripts/lib/venv.sh disable=SC1091
source "$RAIZ/scripts/lib/venv.sh"
# shellcheck source=scripts/lib/estricto.sh disable=SC1091
source "$RAIZ/scripts/lib/estricto.sh"

modo="completo"
cov_salida=""
pytest_rutas=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    --rapido) modo="rapido"; shift ;;
    --solo-lint) modo="solo-lint"; shift ;;
    --solo-pytest) modo="solo-pytest"; shift ;;
    --cov-salida)
      [ "$#" -ge 2 ] || { echo "ci.sh: --cov-salida requiere una ruta" >&2; exit 2; }
      cov_salida="$2"
      shift 2
      ;;
    --)
      shift
      pytest_rutas=("$@")
      break
      ;;
    *) echo "ci.sh: argumento desconocido '$1' (opciones: --rapido, --solo-lint, --solo-pytest, --cov-salida RUTA)" >&2; exit 2 ;;
  esac
done
exigir_python
preparar_venv "$RAIZ/requirements/requirements-dev.txt"

PY="$RAIZ/.venv/bin/python"
export PYTHONDONTWRITEBYTECODE=1
cd "$RAIZ"

if [ "$modo" != "solo-pytest" ]; then
  if command -v shellcheck >/dev/null 2>&1; then
    echo "== shellcheck"
    # Solo fallan los avisos de severidad warning o error. Los de nivel info y style cambian entre
    # versiones de shellcheck (GitHub trae una más nueva que la local): un aviso nuevo no debe romper
    # el CI sin motivo de seguridad. Los avisos reales siguen rompiendo el CI.
    git ls-files -z '*.sh' '.githooks/*' | xargs -0 shellcheck -x -S warning
  else
    echo "== shellcheck"
    omitir_paso shellcheck "no está instalado" || exit 1
  fi

  echo "== ruff check"
  "$PY" -m ruff check --no-cache .
  echo "== ruff format --check"
  "$PY" -m ruff format --check --no-cache .
  echo "== mypy"
  "$PY" -m mypy --cache-dir="${MYPY_CACHE_DIR:-/dev/null}"
  if [ "$modo" = "rapido" ]; then
    echo "== CI local (rápido: sin pytest ni eslint) OK"
    exit 0
  fi
fi

if [ "$modo" != "solo-lint" ]; then
  echo "== pytest (entorno aislado, con cobertura y umbral mínimo de pyproject.toml)"
  # El archivo de datos de cobertura va a un directorio temporal: el CI no deja nada en el repo.
  COV_DIR="$(mktemp -d)"
  trap 'rm -rf "$COV_DIR"' EXIT
  mkdir "$COV_DIR/home"
  # La suite corre con el entorno vacío (env -i): solo PATH (para node, age, git), un HOME temporal y
  # lo mínimo de Python. Sin variables del usuario y, por tests/conftest.py, sin .env:
  # un test que dependa de ellos falla acá igual que en un checkout limpio. Si agregás una variable,
  # sumala también a PERMITIDAS en tests/test_aislamiento.py.
  cov_extra=()
  if [ -n "$cov_salida" ]; then
    cov_extra=(--cov-fail-under=0)
  fi
  env -i PATH="$PATH" HOME="$COV_DIR/home" LANG=C.UTF-8 LC_ALL=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 MADY_CI_AISLADO=1 COVERAGE_FILE="$COV_DIR/.coverage" \
    MADY_CI_ESTRICTO="${CI_ESTRICTO:-0}" \
    "$PY" -m pytest -o cache_dir="$COV_DIR/pytest_cache" -q -n auto --cov --cov-report= \
    "${cov_extra[@]+"${cov_extra[@]}"}" "${pytest_rutas[@]+"${pytest_rutas[@]}"}"
  if [ -n "$cov_salida" ]; then
    mkdir -p "$(dirname "$cov_salida")"
    cp "$COV_DIR/.coverage" "$cov_salida"
  else
    COVERAGE_FILE="$COV_DIR/.coverage" "$PY" -m coverage report
  fi
fi

if [ "$modo" != "solo-pytest" ]; then
  echo "== eslint (JavaScript del sitio; solo desarrollo, ver docs/guias/frontend-lint.md)"
  if command -v node >/dev/null 2>&1 && [ -x "$RAIZ/scripts/node/node_modules/.bin/eslint" ]; then
    (cd "$RAIZ" && scripts/node/node_modules/.bin/eslint -c scripts/node/eslint.config.mjs static/js)
    echo "== eslint (JS embebido en public/*.html, modos original y filtro)"
    (cd "$RAIZ" && PYTHONPATH="$RAIZ/scripts" "$PY" -m tools.lint_html_inline)
  else
    omitir_paso eslint "falta Node 20+ o 'npm ci --prefix scripts/node' (ver docs/guias/frontend-lint.md)" || exit 1
  fi
  echo "== node --test (pruebas unitarias JS)"
  if command -v node >/dev/null 2>&1; then
    shopt -s nullglob
    pruebas_js=(tests/frontend/js/*.test.mjs)
    shopt -u nullglob
    if [ "${#pruebas_js[@]}" -gt 0 ]; then
      (cd "$RAIZ" && node --test "${pruebas_js[@]}")
    else
      echo "Sin archivos *.test.mjs en tests/frontend/js/; se omite node --test."
    fi
  else
    omitir_paso "node --test" "falta Node 20+" || exit 1
  fi
  # HTML: htmlhint sobre lo que se publica en cada modo del CTA (#240, ítem 2). Bloquea: lo resuelve
  # tools.lint_html_modos con el mismo awk de instalar.sh, así que no ve los dos modos mezclados.
  echo "== htmlhint (HTML de las páginas públicas, modos original y filtro)"
  if command -v node >/dev/null 2>&1 && [ -x "$RAIZ/scripts/node/node_modules/.bin/htmlhint" ]; then
    (cd "$RAIZ" && PYTHONPATH="$RAIZ/scripts" "$PY" -m tools.lint_html_modos)
  else
    omitir_paso htmlhint "falta Node 20+ o 'npm ci --prefix scripts/node' (ver docs/guias/frontend-lint.md)" || exit 1
  fi
  echo "== peso de la portada (informe, sin topes ni falla; #247)"
  (cd "$RAIZ" && PYTHONPATH="$RAIZ/scripts" "$PY" -m tools.peso_portada)
fi
echo "== CI local OK"
# SPDX-License-Identifier: AGPL-3.0-or-later
