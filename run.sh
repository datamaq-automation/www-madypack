#!/usr/bin/env bash
# Arranca el backend de www-madypack en 127.0.0.1.
# Uso: ./run.sh [dev|prod] [--puerto N | --puerto=N]
#      ./run.sh probar-correo --destino <casilla>   (manda UN mail de prueba, ver README)
#      ./run.sh reenviar-pendientes [--confirmar] [--lote N] [--pausa S]   (ver README)
#      ./run.sh respaldar-base [--destino CARPETA]   (copia consistente de la base, ver README)
#   dev   recarga automática al cambiar código y sirve public/ (por defecto; busca puerto libre si 8000 está ocupado)
#   prod  sin recarga; el sitio público lo sirve Apache (ver README)
# Funciona desde cualquier directorio. No pisa .env si ya existe.
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$RAIZ"
# shellcheck source=scripts/lib/venv.sh disable=SC1091
source "$RAIZ/scripts/lib/venv.sh"

preparar_env() {
  if [ ! -f "$RAIZ/.env" ]; then
    # install -m 600: el .env guarda secretos y no debe quedar legible por otros usuarios (umask 022).
    install -m 600 "$RAIZ/.env.example" "$RAIZ/.env"
    echo "== creado .env a partir de .env.example (revisar los valores)"
  fi
}

ejecutar_cli() {
  local modulo="$1"
  shift
  exigir_python
  preparar_venv "$RAIZ/requirements/requirements.txt"
  preparar_env
  cd "$RAIZ"
  export PYTHONPATH="$RAIZ"
  exec "$RAIZ/.venv/bin/python" -m "$modulo" "$@"
}

validar_puerto() {
  local valor="$1"
  if ! [[ "$valor" =~ ^[0-9]+$ ]] || [ "$valor" -lt 1 ] || [ "$valor" -gt 65535 ]; then
    echo "Error: --puerto necesita un número entre 1 y 65535." >&2
    exit 2
  fi
}

puerto_ocupado() {
  (exec 3<>"/dev/tcp/127.0.0.1/$1") >/dev/null 2>&1
}

informar_puerto_ocupado() {
  local p="$1"
  echo "Error: el puerto $p ya está en uso en 127.0.0.1." >&2
  if command -v ss >/dev/null 2>&1; then
    ss -ltnp "sport = :$p" 2>/dev/null | tail -n +2 >&2 || true
  fi
  echo "Probá con otro puerto: ./run.sh $modo --puerto $((p + 1))" >&2
}

case "${1:-}" in
  respaldar-base) shift; ejecutar_cli src.infrastructure.cli.respaldar_base "$@" ;;
  reenviar-pendientes) shift; ejecutar_cli src.infrastructure.cli.reenviar_pendientes "$@" ;;
  probar-correo) shift; ejecutar_cli src.infrastructure.cli.probar_correo "$@" ;;
esac

modo="dev"
puerto="8000"
puerto_explicito=0
while [ $# -gt 0 ]; do
  case "$1" in
    dev|prod) modo="$1" ;;
    --puerto)
      shift
      [ $# -gt 0 ] || { echo "Error: --puerto necesita un número entre 1 y 65535." >&2; exit 2; }
      validar_puerto "$1"
      puerto="$1"
      puerto_explicito=1
      ;;
    --puerto=*)
      validar_puerto "${1#--puerto=}"
      puerto="${1#--puerto=}"
      puerto_explicito=1
      ;;
    -h|--help)
      sed -n '2,8p' "$0"
      exit 0
      ;;
    *)
      echo "Error: opción desconocida '$1'. Uso: ./run.sh [dev|prod] [--puerto N | --puerto=N]" >&2
      exit 2
      ;;
  esac
  shift
done

if puerto_ocupado "$puerto"; then
  if [ "$modo" = "dev" ] && [ "$puerto_explicito" -eq 0 ]; then
    puerto_libre=""
    for candidato in $(seq 8001 8020); do
      if ! puerto_ocupado "$candidato"; then
        puerto_libre="$candidato"
        break
      fi
    done
    if [ -z "$puerto_libre" ]; then
      informar_puerto_ocupado "$puerto"
      exit 1
    fi
    echo "== puerto $puerto ocupado; usando http://127.0.0.1:$puerto_libre"
    puerto="$puerto_libre"
  else
    informar_puerto_ocupado "$puerto"
    exit 1
  fi
fi

exigir_python
preparar_venv "$RAIZ/requirements/requirements.txt"
preparar_env

export ENTORNO="$modo"
cd "$RAIZ"
export PYTHONPATH="$RAIZ"

echo "== backend en http://127.0.0.1:$puerto  (modo $modo)"
argumentos=(-m uvicorn src.main:app --host 127.0.0.1 --port "$puerto")
if [ "$modo" = "dev" ]; then
  # dev sirve una copia de public/ con los bloques mp-cta resueltos según ES_WHATSAPP (como el instalador).
  # Se hace al arrancar: --reload no vigila public/, así que si cambia public/ hay que volver a correr ./run.sh dev.
  (cd "$RAIZ" && PYTHONPATH="$RAIZ/scripts" "$RAIZ/.venv/bin/python" -m tools.publicar_dev \
    --origen "$RAIZ/public" --destino "$RAIZ/tmp/public-dev" --env "$RAIZ/.env") || exit 1
  export RUTA_FRONTEND="$RAIZ/tmp/public-dev"
  leer_flag() {
    local clave="$1" defecto="$2" val="${!1:-}"
    if [ -z "$val" ] && [ -f "$RAIZ/.env" ]; then
      val="$(grep -E "^${clave}=" "$RAIZ/.env" | tail -n1 | cut -d= -f2- | tr -d "\"' " || true)"
    fi
    printf '%s' "${val:-$defecto}"
  }
  echo "== salud: http://127.0.0.1:$puerto/api/health"
  echo "== flags dev: ES_WHATSAPP=$(leer_flag ES_WHATSAPP true) ngrams=$(leer_flag ASISTENTE_NGRAMS_HABILITADO false) vista_previa_logo=$(leer_flag ASISTENTE_VISTA_PREVIA_LOGO_HABILITADA false)"
  argumentos+=(--reload --reload-dir "$RAIZ/src")
fi
exec "$RAIZ/.venv/bin/python" "${argumentos[@]}"
# SPDX-License-Identifier: AGPL-3.0-or-later
