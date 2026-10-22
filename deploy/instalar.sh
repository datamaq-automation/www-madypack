#!/usr/bin/env bash
# instalar.sh: despliegue atómico de un release de madypack-backend (BORRADOR, ver deploy/LEEME.md).
#
# Lo ejecuta el servidor como forced command de una clave SSH restringida. El cliente solo puede
# pedir "instalar <commit>": el commit se valida con una regex y no se interpola en ningún shell.
# Los paquetes llegan a $MADY_INCOMING como madypack-backend-<commit>.tar.gz y su .sha256.
#
# Uso (CLI, para pruebas o DevOps):  instalar.sh <commit>
# Uso (SSH forced command):          SSH_ORIGINAL_COMMAND="instalar <commit>"
set -euo pipefail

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

# Configuración desde un archivo propiedad de root (no del usuario de despliegue). El forced command
# de authorized_keys lo fija con MADY_CONFIG=..., así el cliente no puede elegirlo.
if [ -n "${MADY_CONFIG:-}" ]; then
  [ -f "$MADY_CONFIG" ] && [ ! -L "$MADY_CONFIG" ] || die "MADY_CONFIG no es un archivo regular"
  # shellcheck source=/dev/null
  . "$MADY_CONFIG"
fi
uso() {
  echo "uso: instalar <commit de 40 caracteres hexadecimales>" >&2
  exit 2
}

# --- Validación de la configuración --------------------------------------------------------------
[[ "$MADY_RAIZ" =~ ^/[A-Za-z0-9/._-]+$ ]] || die "MADY_RAIZ debe ser una ruta absoluta simple"
[[ "$MADY_RAIZ" != *"/../"* && "$MADY_RAIZ" != */.. ]] || die "MADY_RAIZ no puede tener '..'"
[[ "$MADY_SERVICIO" =~ ^[A-Za-z0-9@._-]+\.service$ ]] || die "MADY_SERVICIO debe terminar en .service"
[[ "$MADY_PUERTO" =~ ^[0-9]+$ ]] && [ "$MADY_PUERTO" -ge 1 ] && [ "$MADY_PUERTO" -le 65535 ] \
  || die "MADY_PUERTO debe ser un número de puerto"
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

MADY_INCOMING="${MADY_INCOMING:-$MADY_RAIZ/incoming}"
[[ "$MADY_INCOMING" =~ ^/[A-Za-z0-9/._-]+$ ]] || die "MADY_INCOMING debe ser una ruta absoluta simple"
if [ -z "$MADY_SALUD_URL" ]; then
  MADY_SALUD_URL="http://127.0.0.1:$MADY_PUERTO/api/salud"
fi
[[ "$MADY_SALUD_URL" =~ ^http://127\.0\.0\.1:[0-9]+/api/salud$ ]] \
  || die "MADY_SALUD_URL debe apuntar a 127.0.0.1 y a /api/salud"

# --- Parseo del pedido (SSH_ORIGINAL_COMMAND o argumentos) ---------------------------------------
commit=""
if [ -n "${SSH_ORIGINAL_COMMAND:-}" ]; then
  # read solo separa por espacios: nada del texto del cliente se ejecuta.
  read -r -a palabras <<< "$SSH_ORIGINAL_COMMAND"
  [ "${#palabras[@]}" -eq 2 ] && [ "${palabras[0]}" = "instalar" ] || uso
  commit="${palabras[1]}"
else
  [ "$#" -eq 1 ] || uso
  commit="$1"
fi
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

# --- Verificación del paquete --------------------------------------------------------------------
for archivo in "$paquete" "$sumfile"; do
  [ -f "$archivo" ] && [ ! -L "$archivo" ] || die "falta $(basename "$archivo") en incoming"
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

destino="$RELEASES/$commit"
if [ -d "$destino" ]; then
  echo "== release $commit ya presente: se reutiliza"
  rm -rf "$tmp"
else
  mv "$tmp" "$destino"
fi

# --- Venv compartido, actualizado solo si cambian los requisitos ---------------------------------
req="$destino/backend/requirements.txt"
[ -f "$req" ] || die "el paquete no trae backend/requirements.txt"
if [ ! -x "$VENV/bin/python" ]; then
  echo "== creando venv"
  "$MADY_PYTHON" -m venv "$VENV"
fi
"$VENV/bin/python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' \
  || die "el venv usa Python anterior a 3.12"
huella="$(sha256sum "$req")"
huella="${huella%% *}"
marca="$VENV/.requisitos.sha256"
if [ "$(cat "$marca" 2>/dev/null || true)" != "$huella" ]; then
  echo "== instalando requisitos"
  "$VENV/bin/python" -m pip install --quiet --disable-pip-version-check -r "$req"
  printf '%s' "$huella" > "$marca"
fi

# --- Activación atómica, reinicio y chequeo ------------------------------------------------------
anterior=""
if [ -L "$CURRENT" ]; then
  anterior="$(basename "$(readlink "$CURRENT")")"
fi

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

echo "== activando $commit"
activar "$commit"
if reiniciar && verificar_salud "$commit"; then
  rm -f -- "$paquete" "$sumfile"
  podar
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
