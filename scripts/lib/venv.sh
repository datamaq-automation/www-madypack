# shellcheck shell=bash
# Funciones compartidas por scripts/ci.sh y run.sh. Se cargan con `source`, no se ejecutan.
# Requiere Python 3.12 o superior. El entorno vive en backend/.venv (ignorado por git).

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
    exit 1
  fi
}

# preparar_venv <archivo-de-requisitos>
# Crea backend/.venv si falta e instala los requisitos solo si cambiaron.
preparar_venv() {
  local requisitos="$1"
  local venv="$RAIZ/backend/.venv"
  local python_sistema
  python_sistema="$(buscar_python)"

  if [ ! -x "$venv/bin/python" ]; then
    echo "== creando backend/.venv"
    "$python_sistema" -m venv "$venv"
  fi
  if ! "$venv/bin/python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)'; then
    echo "Error: backend/.venv usa una versión de Python anterior a 3.12." >&2
    echo "Borrá la carpeta backend/.venv y volvé a correr el script." >&2
    exit 1
  fi

  # pip fijado y verificado por hash, antes de cualquier otra instalación.
  "$venv/bin/python" -m pip install --quiet --disable-pip-version-check \
    --only-binary=:all: --require-hashes -r "$RAIZ/backend/requirements-pip.txt"

  local huella marca
  huella="$("$python_sistema" -c 'import hashlib, sys
print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' "$requisitos")"
  marca="$venv/.instalado-$(basename "$requisitos")"
  if [ "$(cat "$marca" 2>/dev/null)" != "$huella" ]; then
    echo "== instalando dependencias ($(basename "$requisitos"))"
    "$venv/bin/python" -m pip install --quiet --disable-pip-version-check \
      --only-binary=:all: --require-hashes -r "$requisitos"
    printf '%s' "$huella" > "$marca"
  fi
}
# SPDX-License-Identifier: AGPL-3.0-or-later
