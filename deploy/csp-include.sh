#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Escribe la cabecera CSP Report-Only del release en un archivo de inclusión de Apache, la valida y recarga.
# Lo llama deploy/instalar.sh después de un despliegue correcto, solo si MADY_CSP_CONF está definida (opt-in).
# REEMPLAZADO por csp-politica.txt (#50): este camino escribe la cabecera después de activar la versión y no cubre
# --revertir, así que no sirve para una CSP obligatoria. No definir MADY_CSP_CONF. Se retira en el próximo cambio
# de deploy/instalar.sh.
#
# Uso: csp-include.sh <csp-importmap.txt> <plantilla.tmpl> <archivo_conf>
#   Variables:
#     MADY_CSP_SIMULAR=1   no escribe, no valida ni recarga: solo muestra lo que haría.
#     MADY_CSP_RECARGAR=1  recarga Apache si la validación pasa (sin esto, solo escribe y valida).
#     MADY_HTTPD           binario de Apache (por defecto httpd). Valida con «-D SSL -t» y recarga con «-k graceful».
#     MADY_USAR_SUDO=1     si no somos root, escribe y recarga con «sudo -n» (regla de sudoers acotada).
#
# Orden seguro: escribe a un temporal, guarda el anterior como .anterior, mueve atómicamente, valida y recarga.
# Si la validación o la recarga fallan, restaura el .anterior y sale con error: el sitio sigue con la cabecera vieja.
set -euo pipefail

csp_importmap="${1:?falta el archivo de hashes}"
plantilla="${2:?falta la plantilla}"
destino="${3:?falta el archivo de inclusión}"
MADY_HTTPD="${MADY_HTTPD:-httpd}"
MADY_USAR_SUDO="${MADY_USAR_SUDO:-1}"
MADY_CSP_SIMULAR="${MADY_CSP_SIMULAR:-0}"
MADY_CSP_RECARGAR="${MADY_CSP_RECARGAR:-0}"

prefijo=()
if [ "$(id -u)" -ne 0 ] && [ "$MADY_USAR_SUDO" = "1" ]; then
  prefijo=(sudo -n)
fi

log() { echo "== csp: $*"; }
fallo() { echo "!! csp: $*" >&2; exit 1; }

[ -f "$csp_importmap" ] || fallo "no existe $csp_importmap (el release no calculó el hash del importmap)"
[ -f "$plantilla" ] || fallo "no existe la plantilla $plantilla"

# Hashes distintos del importmap, en el formato sha256-… de la CSP. Sin hashes, no hay cabecera que escribir.
hashes="$(cut -f2 "$csp_importmap" | grep -E '^sha256-[A-Za-z0-9+/=]+$' | sort -u | sed "s/.*/'&'/" | paste -sd' ' -)"
[ -n "$hashes" ] || fallo "el archivo de hashes no tiene ningún sha256 válido"

# La cabecera: la plantilla sin sus comentarios, con el hash puesto en script-src.
cabecera="$(grep -v '^#' "$plantilla" | sed "s|__HASHES_IMPORTMAP__|$hashes|")"
[[ "$cabecera" == *"__HASHES_IMPORTMAP__"* ]] && fallo "la plantilla no quedó completa"

if [ "$MADY_CSP_SIMULAR" = "1" ]; then
  log "SIMULACIÓN: no se escribe ni se recarga"
  log "destino: $destino"
  log "cabecera: $cabecera"
  exit 0
fi

dir="$(dirname "$destino")"
tmp="$dir/.$(basename "$destino").tmp.$$"
anterior="$destino.anterior"
trap 'rm -f -- "$tmp"' EXIT

# 1. Escribir el temporal con permisos de lectura para todos y sin escritura para otros.
printf '# Generado por deploy/csp-include.sh: no editar a mano.\n%s\n' "$cabecera" > "$tmp"
chmod 644 -- "$tmp"

# 2. Guardar el anterior (si existe) y mover el nuevo de forma atómica.
if [ -f "$destino" ]; then
  "${prefijo[@]}" cp -p -- "$destino" "$anterior"
fi
"${prefijo[@]}" mv -f -- "$tmp" "$destino"
log "escrito $destino"

restaurar() {
  if [ -f "$anterior" ]; then
    "${prefijo[@]}" mv -f -- "$anterior" "$destino"
  else
    "${prefijo[@]}" rm -f -- "$destino"
  fi
}

# 3. Validar la configuración completa de Apache con el archivo nuevo.
if ! "${prefijo[@]}" "$MADY_HTTPD" -D SSL -t >/dev/null 2>&1; then
  restaurar
  fallo "la configuración no valida con la cabecera nueva; se restauró la anterior"
fi
log "configuración válida"

# 4. Recargar solo si se pidió; si falla, volver a la cabecera anterior y recargar otra vez.
if [ "$MADY_CSP_RECARGAR" = "1" ]; then
  if ! "${prefijo[@]}" "$MADY_HTTPD" -D SSL -k graceful >/dev/null 2>&1; then
    restaurar
    "${prefijo[@]}" "$MADY_HTTPD" -D SSL -k graceful >/dev/null 2>&1 || true
    fallo "la recarga falló; se restauró la cabecera anterior"
  fi
  log "Apache recargado"
else
  log "no se recarga (MADY_CSP_RECARGAR=0): la cabecera toma efecto en la próxima recarga"
fi
