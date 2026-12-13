#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# wrapper-ssh.sh: forced command de la cuenta deploy-madypack-staging (BORRADOR, ver LEEME.md).
#
# Recibe por stdin un tar con EXACTAMENTE dos archivos del paquete:
#   madypack-backend-<commit>.tar.gz y madypack-backend-<commit>.tar.gz.sha256
# y el commit por SSH_ORIGINAL_COMMAND (solo 40 hexadecimales, sin nada más).
# Valida el stream, extrae solo esos dos nombres a incoming/ y llama al instalador por sudo.
# El instalador vuelve a validar todo: este script no es la última barrera.
#
# Entorno: authorized_keys lo ejecuta con `/usr/bin/env -i PATH=...`, así no llegan variables
# inyectadas (~/.ssh/environment, si la cuenta pudiera escribirlo). Aun así el script se re-ejecuta con el entorno limpio y usa
# rutas absolutas para todo.

# Primera línea útil: si no vino ya limpio, se re-ejecuta sin variables heredadas.
if [ "${MADY_ENTORNO_LIMPIO:-}" != "1" ]; then
  exec /usr/bin/env -i MADY_ENTORNO_LIMPIO=1 \
    PATH=/usr/sbin:/usr/bin:/sbin:/bin \
    SSH_ORIGINAL_COMMAND="${SSH_ORIGINAL_COMMAND:-}" \
    MADY_INCOMING="${MADY_INCOMING:-}" MADY_INSTALADOR="${MADY_INSTALADOR:-}" \
    MADY_USAR_SUDO="${MADY_USAR_SUDO:-}" MADY_LIMITE_BYTES="${MADY_LIMITE_BYTES:-}" \
    MADY_TIMEOUT_SEG="${MADY_TIMEOUT_SEG:-}" \
    /bin/bash "$0" "$@"
fi
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
unset BASH_ENV ENV LD_PRELOAD LD_LIBRARY_PATH CDPATH IFS GLOBIGNORE

set -euo pipefail

MADY_INCOMING="${MADY_INCOMING:-/var/lib/deploy-madypack-staging/incoming}"
MADY_INSTALADOR="${MADY_INSTALADOR:-/usr/local/sbin/madypack-staging-install}"
MADY_USAR_SUDO="${MADY_USAR_SUDO:-1}"
MADY_LIMITE_BYTES="${MADY_LIMITE_BYTES:-104857600}" # 100 MB
MADY_TIMEOUT_SEG="${MADY_TIMEOUT_SEG:-120}"

die() { echo "wrapper: $*" >&2; exit 1; }
uso() { echo "uso: <commit de 40 caracteres hexadecimales> por stdin: tar con dos archivos" >&2; exit 2; }

# --- Validación del pedido y de la configuración -----------------------------------------------
sha="${SSH_ORIGINAL_COMMAND:-}"
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] || uso
[[ "$MADY_INCOMING" =~ ^/[A-Za-z0-9/._-]+$ ]] || die "MADY_INCOMING debe ser una ruta absoluta simple"
[[ "$MADY_INSTALADOR" =~ ^/[A-Za-z0-9/._-]+$ ]] || die "MADY_INSTALADOR debe ser una ruta absoluta simple"
[[ "$MADY_USAR_SUDO" == "0" || "$MADY_USAR_SUDO" == "1" ]] || die "MADY_USAR_SUDO debe ser 0 o 1"
[[ "$MADY_LIMITE_BYTES" =~ ^[1-9][0-9]*$ ]] || die "MADY_LIMITE_BYTES inválido"
[[ "$MADY_TIMEOUT_SEG" =~ ^[1-9][0-9]*$ ]] || die "MADY_TIMEOUT_SEG inválido"

nombre="madypack-backend-$sha.tar.gz"
sumnombre="$nombre.sha256"

/usr/bin/mkdir -p "$MADY_INCOMING"
trabajo="$(/usr/bin/mktemp -d "$MADY_INCOMING/.recepcion-XXXXXXXX")"
recibido=0
# cleanup se invoca desde el trap EXIT, que shellcheck no sigue: por eso marca sus líneas como
# inalcanzables (SC2317 en shellcheck 0.10, SC2329 en 0.11). Directiva acotada a esta función.
# shellcheck disable=SC2317,SC2329
cleanup() {
  /usr/bin/rm -rf -- "$trabajo"
  # Si no se llegó a instalar, no dejar los archivos a medias en incoming.
  if [ "$recibido" = "1" ]; then
    /usr/bin/rm -f -- "$MADY_INCOMING/$nombre" "$MADY_INCOMING/$sumnombre"
  fi
}
trap cleanup EXIT

# --- Lectura del stream con límite de tamaño y de tiempo ---------------------------------------
stream="$trabajo/stream.tar"
# Un byte de más para detectar el exceso; timeout corta un stream que nunca termina.
if ! /usr/bin/timeout "$MADY_TIMEOUT_SEG" /usr/bin/head -c "$((MADY_LIMITE_BYTES + 1))" > "$stream"; then
  die "tiempo agotado o error al leer el stream"
fi
tamano="$(/usr/bin/stat -c %s "$stream")"
[ "$tamano" -le "$MADY_LIMITE_BYTES" ] || die "el stream excede el límite de $MADY_LIMITE_BYTES bytes"

# --- El tar debe tener exactamente dos entradas regulares, con los nombres esperados -----------
if ! listado="$(/usr/bin/tar -tvf "$stream" 2>/dev/null)"; then
  die "el stream no es un tar válido o llegó truncado"
fi
if ! nombres="$(/usr/bin/tar -tf "$stream" 2>/dev/null)"; then
  die "el stream no es un tar válido o llegó truncado"
fi
[ "$(printf '%s\n' "$listado" | /usr/bin/grep -c '')" -eq 2 ] || die "el tar debe tener exactamente dos entradas"
while IFS= read -r linea; do
  case "${linea:0:1}" in
    -) ;;
    *) die "el tar contiene una entrada que no es un archivo regular" ;;
  esac
done <<< "$listado"
esperados="$(printf '%s\n%s\n' "$nombre" "$sumnombre" | LC_ALL=C /usr/bin/sort)"
recibidos="$(printf '%s\n' "$nombres" | LC_ALL=C /usr/bin/sort)"
[ "$recibidos" = "$esperados" ] || die "los nombres del tar no son exactamente $nombre y $sumnombre"

# --- Extracción SOLO de esos dos nombres, sin seguir enlaces ni rutas ----------------------------
extraido="$trabajo/extraido"
/usr/bin/mkdir "$extraido"
/usr/bin/tar -xf "$stream" -C "$extraido" --no-same-owner "$nombre" "$sumnombre" \
  || die "no se pudo extraer el paquete"
for archivo in "$nombre" "$sumnombre"; do
  if [ ! -f "$extraido/$archivo" ] || [ -L "$extraido/$archivo" ]; then
    die "extracción insegura de $archivo"
  fi
done
/usr/bin/mv -f -- "$extraido/$nombre" "$MADY_INCOMING/$nombre"
/usr/bin/mv -f -- "$extraido/$sumnombre" "$MADY_INCOMING/$sumnombre"
recibido=1

# --- Instalador por sudo, con los argumentos ya validados -------------------------------------
prefijo=()
if [ "$MADY_USAR_SUDO" = "1" ]; then
  prefijo=(/usr/bin/sudo -n)
fi
set +e
${prefijo[@]+"${prefijo[@]}"} "$MADY_INSTALADOR" "$sha"
rc=$?
set -e
if [ "$rc" -eq 0 ]; then
  recibido=0   # el instalador ya borró los archivos de incoming
fi
exit "$rc"
