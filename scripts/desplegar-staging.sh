#!/usr/bin/env bash
# Envía un paquete ya armado (scripts/empaquetar.sh o el artefacto del CI) al servidor por UN stream,
# igual que el job desplegar-staging de ci.yml: tar con el paquete y su .sha256, y el commit como
# comando SSH. Por defecto va a la cuenta de staging; producción usa --cuenta deploy-madypack, pero
# para producción se llama desde scripts/desplegar-produccion.sh, que agrega las compuertas.
#
# Uso: scripts/desplegar-staging.sh PAQUETE.tar.gz --llave RUTA --known-hosts RUTA \
#        --host HOST --puerto PUERTO --sha256-instalador HEX64 [--cuenta deploy-madypack-staging|deploy-madypack]
#
#   --llave        clave privada de la cuenta de despliegue. La pasa el dueño. No se imprime.
#   --known-hosts  archivo known_hosts verificado a mano. El script no lo crea ni lo guarda.
#   --host         obligatorio. Sin valor por defecto.
#   --puerto       obligatorio. Sin valor por defecto.
#   --sha256-instalador  SHA256 del instalador instalado en el servidor (sha256sum de
#                  /usr/local/sbin/madypack-staging-install o madypack-install), como lo informa DevOps.
#                  Obligatorio: debe coincidir con deploy/instalar.sh del commit del paquete (Issue #68).
#   --cuenta       cuenta de despliegue del servidor. Solo acepta estas dos (lista cerrada).
#                  Por defecto deploy-madypack-staging.
#
# Muestra la salida del instalador y su código de salida. Nunca muestra la llave.
set -euo pipefail

usar() {
  sed -n '2,17p' "$0" >&2
  exit 2
}
error() { echo "desplegar-staging: $*" >&2; exit 2; }

paquete=""
llave=""
known_hosts=""
host=""
puerto=""
cuenta="deploy-madypack-staging"
sha_instalador=""
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
while [ $# -gt 0 ]; do
  case "$1" in
    --cuenta)      [ $# -ge 2 ] || error "--cuenta necesita un valor"; cuenta="$2"; shift 2 ;;
    --llave)       [ $# -ge 2 ] || error "--llave necesita una ruta"; llave="$2"; shift 2 ;;
    --known-hosts) [ $# -ge 2 ] || error "--known-hosts necesita una ruta"; known_hosts="$2"; shift 2 ;;
    --host)        [ $# -ge 2 ] || error "--host necesita un valor"; host="$2"; shift 2 ;;
    --puerto)      [ $# -ge 2 ] || error "--puerto necesita un valor"; puerto="$2"; shift 2 ;;
    --sha256-instalador) [ $# -ge 2 ] || error "--sha256-instalador necesita un valor"; sha_instalador="$2"; shift 2 ;;
    -h|--help)     usar ;;
    -*)            error "opción desconocida '$1'" ;;
    *)
      [ -z "$paquete" ] || error "demasiados argumentos"
      paquete="$1"; shift ;;
  esac
done

[ -n "$paquete" ] || usar
[ -n "$llave" ] || error "falta --llave"
[ -n "$known_hosts" ] || error "falta --known-hosts"
[ -n "$host" ] || error "falta --host (obligatorio, sin valor por defecto)"
[ -n "$puerto" ] || error "falta --puerto (obligatorio, sin valor por defecto)"
[ -n "$sha_instalador" ] || error "falta --sha256-instalador: pedir a DevOps el sha256sum del instalador instalado (ver deploy/LEEME.md)"

case "$cuenta" in
  deploy-madypack-staging|deploy-madypack) ;;
  *) error "--cuenta inválida '$cuenta': solo deploy-madypack-staging o deploy-madypack" ;;
esac
[[ "$host" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$ ]] || error "--host inválido"
[[ "$puerto" =~ ^[0-9]+$ ]] && [ "$puerto" -ge 1 ] && [ "$puerto" -le 65535 ] || error "--puerto inválido"

nombre_paquete="$(basename -- "$paquete")"
[[ "$nombre_paquete" =~ ^madypack-backend-([0-9a-f]{40})\.tar\.gz$ ]] \
  || error "el nombre del paquete debe ser madypack-backend-<commit de 40 hex>.tar.gz"
commit="${BASH_REMATCH[1]}"

# El instalador del servidor no se actualiza solo (Issue #68): tiene que ser el de este commit.
"$AQUI/verificar-instalador.sh" --commit "$commit" --sha256 "$sha_instalador" \
  || error "el instalador del servidor no es el de $commit: actualizarlo antes de desplegar (deploy/LEEME.md); no se envió nada"

[ -f "$paquete" ] && [ ! -L "$paquete" ] || error "no existe el paquete $nombre_paquete"
[ -f "$paquete.sha256" ] && [ ! -L "$paquete.sha256" ] || error "falta $nombre_paquete.sha256"
[ -f "$llave" ] && [ ! -L "$llave" ] || error "la llave no existe o es un enlace"
[ -s "$known_hosts" ] || error "el known_hosts no existe o está vacío"

# Permisos de la llave: sin acceso para grupo ni otros (ssh también lo exige).
modo_llave="$(stat -c '%a' -- "$llave")"
if (( (8#$modo_llave & 077) != 0 )); then
  error "la llave tiene permisos demasiado abiertos; usar chmod 600"
fi

# Verificación local antes de enviar: no se manda un paquete dañado.
directorio="$(cd "$(dirname -- "$paquete")" && pwd)"
if ! (cd "$directorio" && sha256sum -c --status "$nombre_paquete.sha256"); then
  error "el SHA256 del paquete no coincide con su .sha256: no se envía"
fi

echo "Enviando $nombre_paquete a la cuenta $cuenta (commit $commit)..."
set +e
(
  cd "$directorio"
  tar -cf - "$nombre_paquete" "$nombre_paquete.sha256" \
    | ssh -i "$llave" -p "$puerto" \
        -o IdentitiesOnly=yes \
        -o BatchMode=yes \
        -o StrictHostKeyChecking=yes \
        -o UserKnownHostsFile="$known_hosts" \
        "$cuenta@$host" "$commit"
)
codigo=$?
set -e

if [ "$codigo" -eq 0 ]; then
  echo "Instalador: OK (código 0)."
else
  echo "Instalador: falló (código $codigo)." >&2
fi
exit "$codigo"
# SPDX-License-Identifier: AGPL-3.0-or-later
