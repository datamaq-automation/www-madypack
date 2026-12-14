#!/usr/bin/env bash
# Arranca el backend de www-madypack en 127.0.0.1.
# Uso: ./run.sh [dev|prod] [--puerto N]
#      ./run.sh probar-correo --destino <casilla>   (manda UN mail de prueba, ver README)
#      ./run.sh reenviar-pendientes [--confirmar] [--lote N] [--pausa S]   (ver README)
#      ./run.sh respaldar-base [--destino CARPETA]   (copia consistente de la base, ver README)
#   dev   recarga automática al cambiar código y sirve public/ (por defecto)
#   prod  sin recarga; el sitio público lo sirve Apache (ver README)
# Funciona desde cualquier directorio. No pisa .env si ya existe.
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$RAIZ"
# shellcheck source=scripts/lib/venv.sh
source "$RAIZ/scripts/lib/venv.sh"

preparar_env() {
  if [ ! -f "$RAIZ/.env" ]; then
    # install -m 600: el .env guarda secretos y no debe quedar legible por otros usuarios (umask 022).
    install -m 600 "$RAIZ/.env.example" "$RAIZ/.env"
    echo "== creado .env a partir de .env.example (revisar los valores)"
  fi
}

if [ "${1:-}" = "respaldar-base" ]; then
  shift
  exigir_python
  preparar_venv "$RAIZ/requirements/requirements.txt"
  preparar_env
  cd "$RAIZ"
  export PYTHONPATH="$RAIZ/src"
  exec "$RAIZ/.venv/bin/python" -m infrastructure.operacion.respaldar_base "$@"
fi

if [ "${1:-}" = "reenviar-pendientes" ]; then
  shift
  exigir_python
  preparar_venv "$RAIZ/requirements/requirements.txt"
  preparar_env
  cd "$RAIZ"
  export PYTHONPATH="$RAIZ/src"
  exec "$RAIZ/.venv/bin/python" -m infrastructure.operacion.reenviar_pendientes "$@"
fi

if [ "${1:-}" = "probar-correo" ]; then
  shift
  exigir_python
  preparar_venv "$RAIZ/requirements/requirements.txt"
  preparar_env
  cd "$RAIZ"
  export PYTHONPATH="$RAIZ/src"
  exec "$RAIZ/.venv/bin/python" -m infrastructure.operacion.probar_correo "$@"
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
preparar_venv "$RAIZ/requirements/requirements.txt"

preparar_env

export ENTORNO="$modo"
cd "$RAIZ"
export PYTHONPATH="$RAIZ/src"

echo "== backend en http://127.0.0.1:$puerto  (modo $modo)"
argumentos=(-m uvicorn main:app --host 127.0.0.1 --port "$puerto")
if [ "$modo" = "dev" ]; then
  # dev sirve una copia de public/ con los bloques mp-cta resueltos según ES_WHATSAPP (como el instalador).
  # Se hace al arrancar: --reload no vigila public/, así que si cambia public/ hay que volver a correr ./run.sh dev.
  (cd "$RAIZ" && PYTHONPATH="$RAIZ/scripts" "$RAIZ/.venv/bin/python" -m tools.publicar_dev \
    --origen "$RAIZ/public" --destino "$RAIZ/tmp/public-dev" --env "$RAIZ/.env") || exit 1
  export RUTA_FRONTEND="$RAIZ/tmp/public-dev"
  argumentos+=(--reload --reload-dir "$RAIZ/src")
fi
exec "$RAIZ/.venv/bin/python" "${argumentos[@]}"
# SPDX-License-Identifier: AGPL-3.0-or-later
