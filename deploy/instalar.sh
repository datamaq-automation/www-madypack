#!/usr/bin/env bash
# instalar.sh: despliegue atómico de un release de madypack-backend (BORRADOR, ver deploy/LEEME.md).
#
# Lo llama deploy/wrapper-ssh.sh por sudo, con un único argumento: el commit. El wrapper ya valida
# el pedido, pero este script vuelve a validar todo: no confía en quien lo llama.
# Los paquetes llegan a $MADY_INCOMING como madypack-backend-<commit>.tar.gz y su .sha256.
#
# Uso: instalar.sh <commit de 40 caracteres hexadecimales>
#      instalar.sh --revertir <commit>   activa un release ya presente en releases/ (rollback manual)
set -euo pipefail

# Entorno fijo: nada heredado (PATH, BASH_ENV, LD_PRELOAD...) influye en lo que se ejecuta.
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
unset BASH_ENV ENV LD_PRELOAD LD_LIBRARY_PATH CDPATH GLOBIGNORE

# ---------------------------------------------------------------------------------------------
# Configuración. Se toma del entorno (unidad systemd o archivo de DevOps). Sin valores por defecto
# que apunten a un servidor real: MADY_RAIZ, MADY_SERVICIO y MADY_PUERTO son obligatorias.
# ---------------------------------------------------------------------------------------------
MADY_RAIZ="${MADY_RAIZ:-}"            # p. ej. /opt/apache/staging-madypack (a confirmar por DevOps)
MADY_SERVICIO="${MADY_SERVICIO:-}"    # p. ej. madypack-staging.service (a confirmar)
MADY_PUERTO="${MADY_PUERTO:-}"        # p. ej. 8002 u 8100 (a confirmar por DevOps)
MADY_INCOMING="${MADY_INCOMING:-}"    # por defecto $MADY_RAIZ/incoming
MADY_CONSERVAR="${MADY_CONSERVAR:-5}" # releases viejos que se conservan además del actual
MADY_PYTHON="${MADY_PYTHON:-python3.12}"
MADY_SYSTEMCTL="${MADY_SYSTEMCTL:-/usr/bin/systemctl}"
MADY_USAR_SUDO="${MADY_USAR_SUDO:-1}" # 1: systemctl con "sudo -n" (regla de sudoers acotada)
MADY_SALUD_URL="${MADY_SALUD_URL:-}"  # por defecto http://127.0.0.1:$MADY_PUERTO/api/salud
MADY_REINTENTOS="${MADY_REINTENTOS:-15}"
MADY_ESPERA="${MADY_ESPERA:-2}"

die() { echo "instalar: $*" >&2; exit 1; }

# Configuración desde un archivo de root. Antes de leerlo (source) se verifica dueño, grupo y que
# ni grupo ni otros puedan escribirlo: si no, se aborta. Las variables MADY_UID_CONFIG,
# MADY_GID_CONFIG y MADY_DIR_ETC existen solo para las pruebas (en el servidor son 0 y /etc;
# con sudo, env_reset impide que quien llama las fije).
#
# El archivo por defecto sale del nombre con que se instaló este script, así staging y producción
# usan el mismo script sin editarlo (el SHA256 sigue siendo el del commit):
#   /usr/local/sbin/madypack-staging-install -> /etc/madypack-staging/instalar.env
#   /usr/local/sbin/madypack-install         -> /etc/madypack/instalar.env
# Con cualquier otro nombre (por ejemplo instalar.sh, dentro del repo) queda el de staging.
MADY_DIR_ETC="${MADY_DIR_ETC:-/etc}"
nombre_script="$(basename -- "$0")"
if [[ "$nombre_script" =~ ^(madypack(-[a-z0-9]+)*)-install$ ]]; then
  MADY_CONFIG_DEFAULT="$MADY_DIR_ETC/${BASH_REMATCH[1]}/instalar.env"
else
  MADY_CONFIG_DEFAULT="$MADY_DIR_ETC/madypack-staging/instalar.env"
fi

verificar_config() {
  local archivo="$1" datos uid gid modo
  if [ ! -f "$archivo" ] || [ -L "$archivo" ]; then
    die "la configuración $archivo no es un archivo regular"
  fi
  datos="$(stat -c '%u %g %a' -- "$archivo")" || die "no se pudo leer la configuración $archivo"
  read -r uid gid modo <<< "$datos"
  [ "$uid" = "${MADY_UID_CONFIG:-0}" ] || die "la configuración no pertenece al dueño esperado"
  [ "$gid" = "${MADY_GID_CONFIG:-0}" ] || die "la configuración no pertenece al grupo esperado"
  if (( (8#$modo & 022) != 0 )); then
    die "la configuración es escribible por grupo u otros"
  fi
}

if [ -n "${MADY_CONFIG:-}" ]; then
  verificar_config "$MADY_CONFIG"
  # shellcheck source=/dev/null
  . "$MADY_CONFIG"
elif [ -e "$MADY_CONFIG_DEFAULT" ]; then
  verificar_config "$MADY_CONFIG_DEFAULT"
  # shellcheck source=/dev/null
  . "$MADY_CONFIG_DEFAULT"
fi

uso() {
  echo "uso: instalar [--revertir] <commit de 40 caracteres hexadecimales>" >&2
  exit 2
}

# --- Validación de la configuración --------------------------------------------------------------
[[ "$MADY_RAIZ" =~ ^/[A-Za-z0-9/._-]+$ ]] || die "MADY_RAIZ debe ser una ruta absoluta simple"
[[ "$MADY_RAIZ" != *"/../"* && "$MADY_RAIZ" != */.. ]] || die "MADY_RAIZ no puede tener '..'"
[[ "$MADY_SERVICIO" =~ ^[A-Za-z0-9@._-]+\.service$ ]] || die "MADY_SERVICIO debe terminar en .service"
if ! [[ "$MADY_PUERTO" =~ ^[0-9]+$ ]] || [ "$MADY_PUERTO" -lt 1 ] || [ "$MADY_PUERTO" -gt 65535 ]; then
  die "MADY_PUERTO debe ser un número de puerto"
fi
[[ "$MADY_CONSERVAR" =~ ^[1-9][0-9]*$ ]] || die "MADY_CONSERVAR debe ser un entero positivo"
[[ "$MADY_REINTENTOS" =~ ^[1-9][0-9]*$ ]] || die "MADY_REINTENTOS debe ser un entero positivo"
[[ "$MADY_ESPERA" =~ ^[0-9]+$ ]] || die "MADY_ESPERA debe ser un entero"
[[ "$MADY_SYSTEMCTL" =~ ^/[A-Za-z0-9/._-]+$ ]] || die "MADY_SYSTEMCTL debe ser una ruta absoluta"
[[ "$MADY_USAR_SUDO" == "0" || "$MADY_USAR_SUDO" == "1" ]] || die "MADY_USAR_SUDO debe ser 0 o 1"
if ! [[ "$MADY_PYTHON" =~ ^[A-Za-z0-9._/-]+$ ]] || ! command -v "$MADY_PYTHON" >/dev/null 2>&1; then
  die "no se encontró MADY_PYTHON ($MADY_PYTHON)"
fi
[ -x "$MADY_SYSTEMCTL" ] || die "no existe MADY_SYSTEMCTL ($MADY_SYSTEMCTL)"
command -v curl >/dev/null 2>&1 || die "hace falta curl"
command -v flock >/dev/null 2>&1 || die "hace falta flock"
command -v sed >/dev/null 2>&1 || die "hace falta sed"

MADY_INCOMING="${MADY_INCOMING:-$MADY_RAIZ/incoming}"
[[ "$MADY_INCOMING" =~ ^/[A-Za-z0-9/._-]+$ ]] || die "MADY_INCOMING debe ser una ruta absoluta simple"
if [ -z "$MADY_SALUD_URL" ]; then
  MADY_SALUD_URL="http://127.0.0.1:$MADY_PUERTO/api/salud"
fi
[[ "$MADY_SALUD_URL" =~ ^http://127\.0\.0\.1:[0-9]+/api/salud$ ]] \
  || die "MADY_SALUD_URL debe apuntar a 127.0.0.1 y a /api/salud"

# Validación de IDs de medición (opcionales; si están presentes deben cumplir su formato)
if [ -n "${MADY_GA4:-}" ] && ! [[ "$MADY_GA4" =~ ^G-[A-Z0-9]+$ ]]; then
  die "MADY_GA4 debe tener formato G-[A-Z0-9]+"
fi
if [ -n "${MADY_GOOGLE_ADS:-}" ] && ! [[ "$MADY_GOOGLE_ADS" =~ ^AW-[0-9]+$ ]]; then
  die "MADY_GOOGLE_ADS debe tener formato AW-[0-9]+"
fi
if [ -n "${MADY_CLARITY:-}" ] && ! [[ "$MADY_CLARITY" =~ ^[a-z0-9]+$ ]]; then
  die "MADY_CLARITY debe tener formato [a-z0-9]+"
fi
if [ -n "${MADY_META_PIXEL:-}" ] && ! [[ "$MADY_META_PIXEL" =~ ^[0-9]+$ ]]; then
  die "MADY_META_PIXEL debe tener formato [0-9]+"
fi
if [ -n "${MADY_GTM:-}" ] && ! [[ "$MADY_GTM" =~ ^GTM-[A-Z0-9]+$ ]]; then
  die "MADY_GTM debe tener formato GTM-[A-Z0-9]+"
fi
# Modo del CTA del sitio (épica #474; nombres del dueño, 06/12/2026), MADY_CTA_ASISTIDO booleano: false
# (por defecto, modo «directo»: el sitio actual con WhatsApp como canal principal) o true (modo
# «asistido»: Escribinos y asistente como canales; el WhatsApp tras el filtro). Vacío o ausente = false.
# Solo «true» o «false» en minúsculas: otro valor aborta la instalación.
# MADY_CTA_FILTRO, el nombre viejo, se acepta mientras se migran los instalar.env: si falta el nuevo se
# usa con un aviso; si están los dos con valores distintos, la instalación aborta.
for variable_cta in MADY_CTA_ASISTIDO MADY_CTA_FILTRO; do
  if [ -n "${!variable_cta:-}" ] && ! [[ "${!variable_cta}" =~ ^(true|false)$ ]]; then
    die "$variable_cta debe ser true o false"
  fi
done
if [ -n "${MADY_CTA_FILTRO:-}" ]; then
  if [ -n "${MADY_CTA_ASISTIDO:-}" ] && [ "$MADY_CTA_ASISTIDO" != "$MADY_CTA_FILTRO" ]; then
    die "MADY_CTA_ASISTIDO y MADY_CTA_FILTRO (nombre viejo) tienen valores distintos: dejá solo MADY_CTA_ASISTIDO"
  fi
  echo "instalar: aviso: MADY_CTA_FILTRO es el nombre viejo de MADY_CTA_ASISTIDO; renombrala en instalar.env" >&2
  MADY_CTA_ASISTIDO="${MADY_CTA_ASISTIDO:-$MADY_CTA_FILTRO}"
fi
MADY_CTA_ASISTIDO="${MADY_CTA_ASISTIDO:-false}"
# Token del sitio de Chatwoot (widget, épica #580): solo se usa en modo asistido. Formato del token de Chatwoot.
if [ "$MADY_CTA_ASISTIDO" = "true" ] && [ -n "${MADY_CHATWOOT_TOKEN:-}" ] && ! [[ "$MADY_CHATWOOT_TOKEN" =~ ^[A-Za-z0-9_-]{8,128}$ ]]; then
  die "MADY_CHATWOOT_TOKEN debe tener formato [A-Za-z0-9_-]{8,128}"
fi
# Clave PÚBLICA (site key) del widget de Cloudflare Turnstile. Opcional. Claves reales 0x…; las de
# prueba de Cloudflare empiezan con 1x, 2x o 3x. La clave secreta NO va acá: vive en el backend.
if [ -n "${MADY_TURNSTILE_SITEKEY:-}" ] && ! [[ "$MADY_TURNSTILE_SITEKEY" =~ ^[0-3]x[A-Za-z0-9_-]{10,}$ ]]; then
  die "MADY_TURNSTILE_SITEKEY debe tener formato [0-3]x[A-Za-z0-9_-]{10,}"
fi

# Validación de parámetros de consola de despliegue
MADY_RAMA="${MADY_RAMA:-develop}"
[[ "$MADY_RAMA" =~ ^[A-Za-z0-9/._-]+$ ]] || die "MADY_RAMA debe tener formato [A-Za-z0-9/._-]+"

MADY_CONSOLA="${MADY_CONSOLA:-1}"
[[ "$MADY_CONSOLA" =~ ^[01]$ ]] || die "MADY_CONSOLA debe ser 0 o 1"

fecha_despliegue="${MADY_DESPLIEGUE:-$(TZ="America/Argentina/Buenos_Aires" date +'%Y-%m-%dT%H:%M:%S-03:00')}"
[[ "$fecha_despliegue" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(-03:00|[+-][0-9]{2}:[0-9]{2})$ ]] \
  || die "fecha de despliegue debe tener formato ISO"

# --- Funciones de activación, reinicio, chequeo y poda (las usan instalar y --revertir) ----------
activar() {
  # mv -T sobre el mismo sistema de archivos: el cambio de enlace es atómico.
  ln -sfn "$RELEASES/$1" "$MADY_RAIZ/current.nuevo"
  mv -Tf "$MADY_RAIZ/current.nuevo" "$CURRENT"
}

reiniciar() {
  local prefijo=()
  if [ "$MADY_USAR_SUDO" = "1" ]; then
    prefijo=(sudo -n)
  fi
  ${prefijo[@]+"${prefijo[@]}"} "$MADY_SYSTEMCTL" restart "$MADY_SERVICIO"
}

verificar_salud() {
  # Espera a que /api/salud reporte el commit pedido (el valor ya fue validado como hexadecimal).
  local i cuerpo
  for ((i = 1; i <= MADY_REINTENTOS; i++)); do
    cuerpo="$(curl -fsS --max-time 5 "$MADY_SALUD_URL" 2>/dev/null || true)"
    if [[ "$cuerpo" =~ \"commit\"[[:space:]]*:[[:space:]]*\"$1\" ]]; then
      return 0
    fi
    sleep "$MADY_ESPERA"
  done
  return 1
}

podar() {
  local actual nombre_release n=0
  actual="$(basename "$(readlink "$CURRENT")")"
  while read -r nombre_release; do
    [[ "$nombre_release" =~ ^[0-9a-f]{40}$ ]] || continue
    n=$((n + 1))
    if [ "$n" -gt "$MADY_CONSERVAR" ] && [ "$nombre_release" != "$actual" ]; then
      rm -rf -- "${RELEASES:?}/$nombre_release"
      echo "== borrado release viejo $nombre_release"
    fi
  done < <(find "$RELEASES" -mindepth 1 -maxdepth 1 -type d -printf '%T@ %f\n' | sort -rn | cut -d' ' -f2-)
}


# --- Pedido: el commit. Con --revertir solo se activa un release ya presente (sin paquete). ------
modo="instalar"
if [ "${1:-}" = "--revertir" ]; then
  modo="revertir"
  shift
fi
[ "$#" -eq 1 ] || uso
commit="$1"
[[ "$commit" =~ ^[0-9a-f]{40}$ ]] || uso

RELEASES="$MADY_RAIZ/releases"
CURRENT="$MADY_RAIZ/current"
VENV="$MADY_RAIZ/venv"
nombre="madypack-backend-$commit.tar.gz"
paquete="$MADY_INCOMING/$nombre"
sumfile="$paquete.sha256"

mkdir -p "$MADY_RAIZ" "$RELEASES"
exec 9>"$MADY_RAIZ/.despliegue.lock"
flock -n 9 || die "hay otro despliegue en curso"

if [ -e "$CURRENT" ] && [ ! -L "$CURRENT" ]; then
  die "$CURRENT existe y no es un enlace: revisar a mano"
fi

# --- Reversión manual: activar un release que ya está en releases/ ------------------------------
if [ "$modo" = "revertir" ]; then
  [ -d "$RELEASES/$commit" ] || die "no hay release $commit en releases/"
  activo=""
  if [ -L "$CURRENT" ]; then
    activo="$(basename "$(readlink "$CURRENT")")"
  fi
  echo "== revirtiendo a $commit (activo hasta ahora: ${activo:-ninguno})"
  activar "$commit"
  if reiniciar && verificar_salud "$commit"; then
    echo "== reversión a $commit OK"
    exit 0
  fi
  die "la reversión a $commit falló: revisar el servicio"
fi

# --- Verificación del paquete --------------------------------------------------------------------
for archivo in "$paquete" "$sumfile"; do
  if [ ! -f "$archivo" ] || [ -L "$archivo" ]; then
    die "falta $(basename "$archivo") en incoming"
  fi
done

esperado=""
nombre_sha=""
read -r esperado nombre_sha < "$sumfile" || true
[[ "$esperado" =~ ^[0-9a-f]{64}$ ]] || die "el .sha256 no tiene un SHA256 válido"
[ "$nombre_sha" = "$nombre" ] || die "el .sha256 no corresponde a $nombre"
obtenido="$(sha256sum "$paquete")"
obtenido="${obtenido%% *}"
[ "$obtenido" = "$esperado" ] || die "el SHA256 no coincide: el paquete no es el esperado"

while IFS= read -r entrada; do
  case "${entrada:0:1}" in
    -|d) ;;
    *) die "el paquete contiene una entrada no permitida (enlace o especial)" ;;
  esac
done < <(tar -tvzf "$paquete")
while IFS= read -r ruta; do
  case "$ruta" in
    /*|../*|*/../*|*/..|..) die "el paquete contiene una ruta insegura" ;;
  esac
done < <(tar -tzf "$paquete")

# --- Extracción en un directorio temporal y promoción del release ------------------------------
tmp="$(mktemp -d "$RELEASES/.tmp-XXXXXXXX")"
trap 'rm -rf "$tmp"' EXIT
tar -xzf "$paquete" -C "$tmp" --no-same-owner
[ "$(cat "$tmp/VERSION" 2>/dev/null || true)" = "$commit" ] \
  || die "el VERSION del paquete no coincide con el commit pedido"

# --- Versión de estáticos en HTML (cache-busting) y consola de despliegue -------------------------
# Reemplaza __VERSION__ por los 12 primeros caracteres del commit (con fallback "dev" si falta).
version_estaticos="${commit:0:12}"
version_estaticos="${version_estaticos:-dev}"
commit_consola="${commit:-dev}"
[[ "$commit_consola" =~ ^[0-9a-f]{40}$ || "$commit_consola" == "dev" ]] \
  || die "commit debe ser de 40 caracteres hexadecimales o 'dev'"

# Bloques por modo del CTA (épica #474): en el HTML, las líneas entre «<!-- mp-cta:directo -->» o
# «<!-- mp-cta:asistido -->» (o «/* mp-cta:asistido */» dentro de un <script>) y «<!-- /mp-cta -->» solo
# quedan si coinciden con MADY_CTA_ASISTIDO (false = «directo», true = «asistido»); las líneas marcadoras
# se quitan siempre. Así, en modo «directo» el HTML servido es el de siempre, sin rastro del modo
# «asistido». Los nombres viejos de los marcadores («original» = directo, «filtro» = asistido) se aceptan
# mientras se migra el HTML. Un bloque sin cerrar, anidado o con otro nombre aborta la instalación.
cta_modo="directo"
if [ "$MADY_CTA_ASISTIDO" = "true" ]; then cta_modo="asistido"; fi
resolver_bloques_cta() {
  local archivo="$1" salida
  salida="$(mktemp "${archivo}.XXXXXX")"
  awk -v modo="$cta_modo" '
    function normal(m) { return m == "original" ? "directo" : (m == "filtro" ? "asistido" : m) }
    /^[[:space:]]*(<!-- |[/][*] )mp-cta:(directo|asistido|original|filtro)( -->| [*][/])[[:space:]]*$/ {
      if (dentro) { exit 2 }
      nombre = $0; sub(/^.*mp-cta:/, "", nombre); sub(/ .*$/, "", nombre)
      dentro = 1; copiar = (normal(nombre) == normal(modo)); next
    }
    /^[[:space:]]*(<!-- |[/][*] )[/]mp-cta( -->| [*][/])[[:space:]]*$/ {
      if (!dentro) { exit 2 }
      dentro = 0; copiar = 1; next
    }
    /mp-cta:/ { exit 2 }
    { if (!dentro || copiar) print }
    END { if (dentro) exit 2 }
  ' "$archivo" > "$salida" || { rm -f "$salida"; die "bloques mp-cta mal formados en $archivo"; }
  cat "$salida" > "$archivo" || { rm -f "$salida"; die "no se pudo escribir $archivo"; }
  rm -f "$salida"
}

# Antes de resolver: cualquier línea con «mp-cta» que no sea un marcador válido (abrir con mp-cta:directo,
# mp-cta:asistido o sus nombres viejos original y filtro, o cerrar con /mp-cta, en una línea propia) aborta con el archivo y la línea, sin activar nada.
verificar_marcadores_cta() {
  local archivo="$1" invalidas
  invalidas="$(grep -nE 'mp-cta' "$archivo" \
    | grep -vE '^[0-9]+:[[:space:]]*(<!-- |/\* )(mp-cta:(directo|asistido|original|filtro)|/mp-cta)( -->| \*/)[[:space:]]*$' || true)"
  [ -z "$invalidas" ] || die "marcador mp-cta inválido en ${archivo#"$tmp"/} (línea: ${invalidas%%$'\n'*})"
}

while IFS= read -r -d '' archivo_html; do
  verificar_marcadores_cta "$archivo_html"
  resolver_bloques_cta "$archivo_html"
  sed -i "s/__VERSION__/${version_estaticos}/g" "$archivo_html"
  if [ "$MADY_CONSOLA" = "0" ]; then
    sed -i '/<!-- CONSOLA_DESPLIEGUE -->/,/<!-- \/CONSOLA_DESPLIEGUE -->/d' "$archivo_html"
    sed -i "s|<script>console\.info({commit: '__COMMIT__', rama: '__RAMA__', desplegado: '__DESPLIEGUE__'});</script>||g" "$archivo_html"
  else
    sed -i \
      -e "s|__COMMIT__|${commit_consola}|g" \
      -e "s|__RAMA__|${MADY_RAMA}|g" \
      -e "s|__DESPLIEGUE__|${fecha_despliegue}|g" \
      "$archivo_html"
  fi
done < <(find "$tmp" -type f -name "*.html" -print0)

# --- Indexación: robots.txt, sitemap.xml y noindex según INDEXABLE (de instalar.env; sin valor, false)
# Corre sobre la copia nueva, antes de promover el release: si falla, no se activa nada.
export INDEXABLE="${INDEXABLE:-false}"
PYTHONPATH="$tmp/backend/src" "$MADY_PYTHON" -m cotizaciones.infrastructure.indexacion "$tmp/frontend" \
  || die "no se pudo generar la indexación (robots.txt, sitemap.xml y noindex)"

# Versiona en los HTML del release la referencia "<nombre>?v=<version_estaticos>" con el hash de 12 caracteres
# del contenido final del archivo, no del commit (#180). Así, reinstalar el mismo commit con otra configuración
# cambia la URL y el navegador y Cloudflare no sirven la copia vieja (caché de 4 h). Sin el archivo, no hace nada:
# la referencia queda con la versión del commit. Uso: versionar_por_contenido <ruta_archivo> <nombre_publico>
versionar_por_contenido() {
  local ruta="$1" nombre="$2" nombre_re hash archivo_html
  [ -f "$ruta" ] || return 0
  nombre_re="${nombre//./\\.}"
  hash="$(sha256sum "$ruta" | cut -c1-12)"
  while IFS= read -r -d '' archivo_html; do
    sed -i "s|${nombre_re}?v=${version_estaticos}|${nombre}?v=${hash}|g" "$archivo_html"
  done < <(find "$tmp" -type f -name "*.html" -print0)
}

# --- Medición: reemplazo de marcadores por variables de entorno (vacías si no están definidas) ---
cfg_medicion="$tmp/frontend/assets/js/medicion-config.js"
if [ -f "$cfg_medicion" ]; then
  sed -i \
    -e "s/__GA4__/${MADY_GA4:-}/g" \
    -e "s/__GOOGLE_ADS__/${MADY_GOOGLE_ADS:-}/g" \
    -e "s/__CLARITY__/${MADY_CLARITY:-}/g" \
    -e "s/__META_PIXEL__/${MADY_META_PIXEL:-}/g" \
    -e "s/__GTM__/${MADY_GTM:-}/g" \
    "$cfg_medicion" || die "no se pudo configurar la medición en $cfg_medicion"
fi
# La versión de medicion-config.js va después de inyectar la medición: su contenido final incluye los IDs.
versionar_por_contenido "$cfg_medicion" "medicion-config.js"
# --- Turnstile: la clave pública reemplaza el marcador, si el paquete lo trae. Sin valor, el marcador
# queda y el frontend no carga nada de Cloudflare. Sin el archivo, no hace nada.
cfg_formulario="$tmp/frontend/assets/js/formulario-config.js"
if [ -n "${MADY_TURNSTILE_SITEKEY:-}" ] && [ -f "$cfg_formulario" ]; then
  sed -i "s/__TURNSTILE_SITEKEY__/${MADY_TURNSTILE_SITEKEY}/g" "$cfg_formulario" \
    || die "no se pudo configurar Turnstile en $cfg_formulario"
fi
# --- Modo del CTA: el comodín siempre se reemplaza (sin MADY_CTA_ASISTIDO, por «false»). Se aceptan el
# nombre nuevo (__CTA_ASISTIDO__) y el viejo (__CTA_FILTRO__) mientras se migra el JS. Sin el archivo, no hace nada.
if [ -f "$cfg_formulario" ]; then
  sed -i -e "s/__CTA_ASISTIDO__/${MADY_CTA_ASISTIDO}/g" -e "s/__CTA_FILTRO__/${MADY_CTA_ASISTIDO}/g" "$cfg_formulario" \
    || die "no se pudo configurar el modo del CTA en $cfg_formulario"
  # Token del widget de Chatwoot (épica #580): solo se publica en modo asistido; en directo, vacío.
  token_chatwoot=""
  if [ "$MADY_CTA_ASISTIDO" = "true" ]; then token_chatwoot="${MADY_CHATWOOT_TOKEN:-}"; fi
  sed -i "s/__CHATWOOT_TOKEN__/${token_chatwoot}/g" "$cfg_formulario" \
    || die "no se pudo configurar el token del widget en $cfg_formulario"
fi
# Verificación posterior: nada del modo del CTA puede quedar sin resolver en lo que se va a publicar.
if grep -rlE '__CTA_(ASISTIDO|FILTRO)__' "$tmp/frontend" >/dev/null 2>&1; then
  die "quedó un comodín del modo del CTA sin reemplazar en el frontend ($(cd "$tmp" && grep -rlE '__CTA_(ASISTIDO|FILTRO)__' frontend | head -3 | tr '\n' ' '))"
fi
if grep -rlE 'mp-cta' "$tmp/frontend" >/dev/null 2>&1; then
  die "quedó una mención de mp-cta sin resolver en el frontend ($(cd "$tmp" && grep -rlE 'mp-cta' frontend | head -3 | tr '\n' ' '))"
fi
# --- Versión de formulario-config.js: va después de Turnstile, porque la clave forma parte del contenido (#180).
versionar_por_contenido "$cfg_formulario" "formulario-config.js"
# --- Hash CSP del importmap: después de TODOS los reemplazos de HTML (el importmap lleva la versión y cambia
# con cada release). El archivo queda en el release; DevOps lo usa en la cabecera script-src (sin 'unsafe-inline').
# Lo calcula cotizaciones.infrastructure.csp_importmap sobre el texto exacto del bloque. Sin importmap, no escribe.
csp_salida="$tmp/csp-importmap.txt"
rm -f -- "$csp_salida"
PYTHONPATH="$tmp/backend/src" "$MADY_PYTHON" -m cotizaciones.infrastructure.csp_importmap "$tmp/frontend" "$csp_salida" \
  || die "no se pudo calcular el hash CSP del importmap"
destino="$RELEASES/$commit"
if [ -d "$destino" ] && diff -rq "$tmp" "$destino" >/dev/null 2>&1; then
  echo "== release $commit ya presente, con la misma indexación: se reutiliza"
  rm -rf "$tmp"
elif [ -d "$destino" ]; then
  echo "== release $commit ya presente con otra indexación: se reemplaza"
  rm -rf "$destino.reemplazado"
  mv "$destino" "$destino.reemplazado"
  mv "$tmp" "$destino"
  rm -rf "$destino.reemplazado"
else
  mv "$tmp" "$destino"
fi

# Release de root, legible por todos y sin escritura para grupo ni otros: la cuenta del servicio
# (madypack-staging) puede leerlo pero no modificarlo. Solo escribe /var/lib/madypack-staging.
ajustar_permisos() {
  if [ "$(id -u)" -eq 0 ]; then
    chown -R root:root -- "$1"
  fi
  chmod -R u+rwX,go+rX,go-w -- "$1"
  if [ -n "$(find "$1" -perm /022 -print -quit)" ]; then
    die "quedan permisos de escritura para grupo u otros en el release"
  fi
}
ajustar_permisos "$destino"
# Hash CSP del importmap de este release (valor de cabecera, no es un secreto): se informa en la consola.
if [ -f "$destino/csp-importmap.txt" ]; then
  echo "== hash CSP del importmap de $commit (para script-src; lo aplica DevOps):"
  cat -- "$destino/csp-importmap.txt"
fi

# --- Venv compartido, actualizado solo si cambian los requisitos ---------------------------------
req="$destino/backend/requirements.txt"
[ -f "$req" ] || die "el paquete no trae backend/requirements.txt"
if [ ! -x "$VENV/bin/python" ]; then
  echo "== creando venv"
  "$MADY_PYTHON" -m venv "$VENV"
fi
# pip fijado y verificado por hash antes de instalar las dependencias del release.
"$VENV/bin/python" -m pip install --quiet --disable-pip-version-check \
  --only-binary=:all: --require-hashes -r "$destino/backend/requirements-pip.txt"
"$VENV/bin/python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' \
  || die "el venv usa Python anterior a 3.12"
huella="$(sha256sum "$req")"
huella="${huella%% *}"
marca="$VENV/.requisitos.sha256"
if [ "$(cat "$marca" 2>/dev/null || true)" != "$huella" ]; then
  echo "== instalando requisitos"
  "$VENV/bin/python" -m pip install --quiet --disable-pip-version-check \
    --only-binary=:all: --require-hashes -r "$req"
  printf '%s' "$huella" > "$marca"
fi

# --- Activación atómica, reinicio y chequeo ------------------------------------------------------
anterior=""
if [ -L "$CURRENT" ]; then
  anterior="$(basename "$(readlink "$CURRENT")")"
fi

echo "== activando $commit"
activar "$commit"
if reiniciar && verificar_salud "$commit"; then
  rm -f -- "$paquete" "$sumfile"
  podar
  # Cabecera CSP con el hash del importmap (opt-in: solo si MADY_CSP_CONF está en instalar.env). Un fallo acá
  # no revierte el despliegue, que ya quedó activo: avisa y el sitio sigue con la cabecera anterior.
  if [ -n "${MADY_CSP_CONF:-}" ]; then
    "$destino/deploy/csp-include.sh" "$destino/csp-importmap.txt" "$destino/deploy/csp-report-only.tmpl" \
      "$MADY_CSP_CONF" || echo "!! la cabecera CSP no se aplicó; el despliegue sí quedó activo" >&2
  fi
  echo "== despliegue de $commit OK"
  exit 0
fi

echo "!! el chequeo de $commit falló" >&2
if [ -n "$anterior" ] && [ -d "$RELEASES/$anterior" ]; then
  echo "== revirtiendo a $anterior" >&2
  activar "$anterior"
  reiniciar || true
  if verificar_salud "$anterior"; then
    die "despliegue de $commit falló; se revirtió a $anterior"
  fi
  die "despliegue de $commit falló y tampoco responde $anterior: revisar el servicio"
fi
die "despliegue de $commit falló y no hay release anterior al que volver"
