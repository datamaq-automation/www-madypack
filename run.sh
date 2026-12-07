#!/usr/bin/env bash
# Arranca el backend de www-madypack en 127.0.0.1.
# Uso: ./run.sh [dev|prod] [--puerto N]
#      ./run.sh probar-correo --destino <casilla>   (manda UN mail de prueba, ver README)
#      ./run.sh reenviar-pendientes [--confirmar] [--lote N] [--pausa S]   (ver README)
#      ./run.sh respaldar-base [--destino CARPETA]   (copia consistente de la base, ver README)
#   dev   recarga automática al cambiar código y sirve frontend/ (por defecto)
#   prod  sin recarga; el frontend lo sirve Apache (ver README)
# Funciona desde cualquier directorio. No pisa backend/.env si ya existe.
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$RAIZ"
# shellcheck source=scripts/lib/venv.sh
source "$RAIZ/scripts/lib/venv.sh"

preparar_env() {
  if [ ! -f "$RAIZ/backend/.env" ]; then
    # install -m 600: el .env guarda secretos y no debe quedar legible por otros usuarios (umask 022).
    install -m 600 "$RAIZ/backend/.env.example" "$RAIZ/backend/.env"
    echo "== creado backend/.env a partir de .env.example (revisar los valores)"
  fi
}

if [ "${1:-}" = "respaldar-base" ]; then
  shift
  exigir_python
  preparar_venv "$RAIZ/backend/requirements.txt"
  preparar_env
  cd "$RAIZ/backend"
  export PYTHONPATH="$RAIZ/backend/src"
  exec "$RAIZ/backend/.venv/bin/python" -m cotizaciones.infrastructure.respaldar_base "$@"
fi

if [ "${1:-}" = "reenviar-pendientes" ]; then
  shift
  exigir_python
  preparar_venv "$RAIZ/backend/requirements.txt"
  preparar_env
  cd "$RAIZ/backend"
  export PYTHONPATH="$RAIZ/backend/src"
  exec "$RAIZ/backend/.venv/bin/python" -m cotizaciones.infrastructure.reenviar_pendientes "$@"
fi

if [ "${1:-}" = "probar-correo" ]; then
  shift
  exigir_python
  preparar_venv "$RAIZ/backend/requirements.txt"
  preparar_env
  cd "$RAIZ/backend"
  export PYTHONPATH="$RAIZ/backend/src"
  exec "$RAIZ/backend/.venv/bin/python" -m cotizaciones.infrastructure.probar_correo "$@"
fi

modo="dev"
puerto="8000"
while [ $# -gt 0 ]; do
  case "$1" in
    dev|prod) modo="$1" ;;
    --puerto)
      shift
      if [ $# -eq 0 ] || ! [[ "$1" =~ ^[0-9]+$ ]] || [ "$1" -lt 1 ] || [ "$1" -gt 65535 ]; then
        echo "Error: --puerto necesita un número entre 1 y 65535." >&2
        exit 2
      fi
      puerto="$1"
      ;;
    -h|--help)
      sed -n '2,7p' "$0"
      exit 0
      ;;
    *)
      echo "Error: opción desconocida '$1'. Uso: ./run.sh [dev|prod] [--puerto N]" >&2
      exit 2
      ;;
  esac
  shift
done

exigir_python
preparar_venv "$RAIZ/backend/requirements.txt"

preparar_env

export ENTORNO="$modo"
cd "$RAIZ/backend"
export PYTHONPATH="$RAIZ/backend/src"

echo "== backend en http://127.0.0.1:$puerto  (modo $modo)"
argumentos=(-m uvicorn cotizaciones.infrastructure.app:crear_app_desde_entorno
  --factory --host 127.0.0.1 --port "$puerto")
if [ "$modo" = "dev" ]; then
  argumentos+=(--reload --reload-dir "$RAIZ/backend/src")
fi
exec "$RAIZ/backend/.venv/bin/python" "${argumentos[@]}"
# SPDX-License-Identifier: AGPL-3.0-or-later
