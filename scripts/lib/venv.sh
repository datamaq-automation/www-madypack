# shellcheck shell=bash
# scripts/lib/venv.sh
# Funciones compartidas por scripts/ci.sh y run.sh. Se cargan con `source`, no se ejecutan.
# Requiere Python 3.12 o superior. El entorno vive en .venv/ (ignorado por git).

buscar_python() {
  local candidato
  for candidato in python3.12 python3.13 python3.14 python3 python; do
    if command -v "$candidato" >/dev/null 2>&1 &&
       "$candidato" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
      command -v "$candidato"
      return 0
    fi
  done
  return 1
}

exigir_python() {
  if ! buscar_python >/dev/null; then
    echo "Error: hace falta Python 3.12 o superior y no se encontró en el PATH." >&2
    echo "Instalalo (https://www.python.org/downloads/) y volvé a correr el script." >&2
    return 1
  fi
}

_huella_archivo() {
  local python_sistema="$1"
  local archivo="$2"
  "$python_sistema" -c 'import hashlib, sys
print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' "$archivo"
}

_instalar_requisitos() {
  local venv="$1"
  local python_sistema="$2"
  local requisitos="$3"
  local huella marca
  huella="$(_huella_archivo "$python_sistema" "$requisitos")"
  marca="$venv/.instalado-$(basename "$requisitos")"
  if [ "$(cat "$marca" 2>/dev/null || true)" = "$huella" ]; then
    return 0
  fi
  echo "== instalando dependencias ($(basename "$requisitos"))"
  if command -v uv >/dev/null 2>&1; then
    uv pip install --python "$venv/bin/python" --quiet \
      --only-binary=:all: --require-hashes -r "$requisitos"
  else
    "$venv/bin/python" -m pip install --quiet --disable-pip-version-check \
      --only-binary=:all: --require-hashes -r "$requisitos"
  fi
  printf '%s' "$huella" > "$marca"
}

# preparar_venv <archivo-de-requisitos>
# Crea .venv/ si falta e instala los requisitos solo si cambiaron.
preparar_venv() {
  local requisitos="$1"
  local venv="$RAIZ/.venv"
  local python_sistema
  python_sistema="$(buscar_python)"

  if [ ! -x "$venv/bin/python" ]; then
    echo "== creando .venv"
    if command -v uv >/dev/null 2>&1; then
      uv venv --python "$python_sistema" --seed "$venv"
    else
      "$python_sistema" -m venv "$venv"
    fi
  fi
  if ! "$venv/bin/python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)'; then
    echo "Error: .venv usa una versión de Python anterior a 3.12." >&2
    echo "Borrá la carpeta .venv y volvé a correr el script." >&2
    return 1
  fi

  _instalar_requisitos "$venv" "$python_sistema" "$RAIZ/requirements/requirements-pip.txt"
  _instalar_requisitos "$venv" "$python_sistema" "$requisitos"
}
# SPDX-License-Identifier: AGPL-3.0-or-later
