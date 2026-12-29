#!/usr/bin/env bash
# scripts/desplegar-produccion.sh
# Despliega a PRODUCCIÓN un commit de main, a pedido del dueño (disparador local).
# La llave de la cuenta deploy-madypack vive solo en la PC del dueño, no en GitHub (RFC #1 §7): nadie
# más puede dispararlo. El script corta en el primer problema y, en este orden:
#   1. trae origin/main y resuelve el commit (por defecto, la punta de origin/main);
#   2. exige que el commit pertenezca a origin/main (nunca una rama de trabajo);
#   3. exige que el instalador instalado en el servidor sea el de deploy/instalar.sh de ese commit
#      (scripts/verificar-instalador.sh); el instalador no se copia solo, así que hay que actualizarlo
#      antes de desplegar si cambió;
#   4. exige que el CI local (scripts/ci.sh) salga en verde sobre ese commit: el árbol de trabajo tiene
#      que estar limpio y HEAD en el commit. (Con CI de GitHub apagado, esta es la verificación.)
#   5. arma el paquete del commit con scripts/empaquetar.sh (git archive del commit exacto, VERSION y
#      SHA256) y lo verifica;
#   6. muestra qué va a desplegar y pide escribir DESPLEGAR;
#   7. lo envía con scripts/desplegar-staging.sh --cuenta deploy-madypack.
#
# Modo heredado (--artefacto-ci): en lugar del paso 4 y 5 exige una corrida verde de ci.yml en GitHub
# para ese commit y baja su artefacto. Solo sirve si el workflow de CI vuelve a estar activo.
#
# Uso: scripts/desplegar-produccion.sh --llave RUTA --known-hosts RUTA --host HOST --puerto PUERTO \
#        --sha256-instalador HEX64 [--commit HASH40] [--artefacto-ci] [--simular]
#
#   --llave, --known-hosts, --host, --puerto   igual que scripts/desplegar-staging.sh (obligatorios).
#   --sha256-instalador  SHA256 del instalador instalado en el servidor (sha256sum
#                        /usr/local/sbin/madypack-install), tal como lo informa DevOps. Obligatorio.
#   --commit    hash completo de un commit de main. Por defecto, la punta de origin/main.
#               Con el modo por defecto, HEAD tiene que estar en ese commit (hacer checkout antes).
#   --artefacto-ci  usa el artefacto y la corrida de GitHub Actions (requiere gh autenticado y CI activo).
#   --simular   hace los pasos 1 a 5 y muestra lo que haría; no pide confirmación ni se conecta.
#   --config RUTA  archivo local con host, puerto y rutas (issue #494). Por defecto, si existe,
#               ~/.config/madypack/despliegue.env. Formato CLAVE=valor (sin comillas ni espacios) con las
#               claves HOST, PUERTO, LLAVE (ruta, nunca el contenido), KNOWN_HOSTS, SHA256_INSTALADOR y
#               URL_SITIO. Tiene que ser del usuario y de modo 600 o 400; no se ejecuta con `source`.
#               Lo que se pasa por línea de comandos manda sobre el archivo. Nunca va dentro del repo.
#   --verificar-despues  corre scripts/verificar-sitio.sh --produccion contra la URL pública antes (línea base,
#               tiene que salir bien) y después del despliegue; si la verificación posterior falla,
#               sale con 4 (el sitio quedó desplegado: decidir el rollback). Usa solo lecturas por curl.
#   --url-sitio URL  sitio público para --verificar-despues (por defecto URL_SITIO del archivo o
#               https://madypack.com.ar).
#
# Códigos de salida: 0 = desplegado; 1 = el instalador del servidor falló (se revierte solo);
#   2 = argumentos o compuertas (nada se envió); 3 = el dueño no confirmó (nada se envió);
#   4 = desplegado, pero la verificación posterior (--verificar-despues) falló.
# Requiere: git, tar y sha256sum (modo por defecto); además gh (autenticado) y python3 con --artefacto-ci.
# Nunca muestra la llave.
set -euo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RAIZ="$(cd "$AQUI/.." && pwd)"
cd "$RAIZ"

usar() {
  sed -n '2,/^set -euo/p' "$0" | sed '$d' >&2
  exit 2
}
error() { echo "desplegar-produccion: $*" >&2; exit 2; }

llave=""
known_hosts=""
host=""
puerto=""
commit=""
sha_instalador=""
simular=0
artefacto_ci=0
config=""
verificar_despues=0
url_sitio=""
while [ $# -gt 0 ]; do
  case "$1" in
    --llave)       [ $# -ge 2 ] || error "--llave necesita una ruta"; llave="$2"; shift 2 ;;
    --known-hosts) [ $# -ge 2 ] || error "--known-hosts necesita una ruta"; known_hosts="$2"; shift 2 ;;
    --host)        [ $# -ge 2 ] || error "--host necesita un valor"; host="$2"; shift 2 ;;
    --puerto)      [ $# -ge 2 ] || error "--puerto necesita un valor"; puerto="$2"; shift 2 ;;
    --commit)      [ $# -ge 2 ] || error "--commit necesita un hash"; commit="$2"; shift 2 ;;
    --sha256-instalador) [ $# -ge 2 ] || error "--sha256-instalador necesita un valor"; sha_instalador="$2"; shift 2 ;;
    --artefacto-ci) artefacto_ci=1; shift ;;
    --simular)     simular=1; shift ;;
    --config)      [ $# -ge 2 ] || error "--config necesita una ruta"; config="$2"; shift 2 ;;
    --url-sitio)   [ $# -ge 2 ] || error "--url-sitio necesita una URL"; url_sitio="$2"; shift 2 ;;
    --verificar-despues) verificar_despues=1; shift ;;
    -h|--help)     usar ;;
    *)             error "argumento desconocido '$1'" ;;
  esac
done

# Archivo de configuración local (issue #494): rellena solo lo que no vino por línea de comandos.
if [ -z "$config" ] && [ -f "$HOME/.config/madypack/despliegue.env" ]; then
  config="$HOME/.config/madypack/despliegue.env"
fi
if [ -n "$config" ]; then
  [ -f "$config" ] || error "no existe el archivo de configuración $config"
  [ "$(stat -c %u "$config")" = "$(id -u)" ] || error "$config tiene que ser del usuario actual"
  case "$(stat -c %a "$config")" in
    600|400) ;;
    *) error "$config tiene que tener modo 600 o 400 (chmod 600 $config)" ;;
  esac
  while IFS= read -r linea || [ -n "$linea" ]; do
    case "$linea" in ''|'#'*) continue ;; esac
    [[ "$linea" =~ ^(HOST|PUERTO|LLAVE|KNOWN_HOSTS|SHA256_INSTALADOR|URL_SITIO)=([^[:space:]]*)$ ]] \
      || error "línea no válida en $config (solo CLAVE=valor con HOST, PUERTO, LLAVE, KNOWN_HOSTS, SHA256_INSTALADOR o URL_SITIO)"
    valor="${BASH_REMATCH[2]}"
    case "${BASH_REMATCH[1]}" in
      HOST)              [ -n "$host" ] || host="$valor" ;;
      PUERTO)            [ -n "$puerto" ] || puerto="$valor" ;;
      LLAVE)             [ -n "$llave" ] || llave="$valor" ;;
      KNOWN_HOSTS)       [ -n "$known_hosts" ] || known_hosts="$valor" ;;
      SHA256_INSTALADOR) [ -n "$sha_instalador" ] || sha_instalador="$valor" ;;
      URL_SITIO)         [ -n "$url_sitio" ] || url_sitio="$valor" ;;
    esac
  done < "$config"
fi
[ -n "$url_sitio" ] || url_sitio="https://madypack.com.ar"

[ -n "$llave" ] || error "falta --llave"
[ -n "$known_hosts" ] || error "falta --known-hosts"
[ -n "$host" ] || error "falta --host (obligatorio, sin valor por defecto)"
[ -n "$puerto" ] || error "falta --puerto (obligatorio, sin valor por defecto)"
[ -n "$sha_instalador" ] || error "falta --sha256-instalador: pedir a DevOps el sha256sum de /usr/local/sbin/madypack-install"
[[ "$sha_instalador" =~ ^[0-9a-f]{64}$ ]] || error "--sha256-instalador debe tener 64 caracteres hexadecimales en minúscula"
if [ "$artefacto_ci" -eq 1 ]; then
  requeridos="git gh python3 sha256sum"
else
  requeridos="git tar sha256sum"
fi
for comando in $requeridos; do
  command -v "$comando" > /dev/null 2>&1 || error "falta el comando '$comando'"
done

echo "== 1/5 Commit"
git fetch -q origin main || error "no pude traer origin/main (¿hay red y el remoto se llama origin?)"
punta="$(git rev-parse --verify -q 'origin/main^{commit}')" || error "no existe origin/main"
if [ -z "$commit" ]; then
  commit="$punta"
else
  [[ "$commit" =~ ^[0-9a-f]{40}$ ]] || error "--commit debe ser un hash completo de 40 caracteres hexadecimales"
  git cat-file -e "$commit^{commit}" 2> /dev/null || error "el commit $commit no existe en este clon"
fi
echo "   $(git log -1 --format='%h %s' "$commit")"

echo "== 2/5 El commit pertenece a origin/main"
git merge-base --is-ancestor "$commit" origin/main \
  || error "el commit $commit NO pertenece a origin/main: en producción solo se despliega lo que está en main"
echo "   OK"

if [ "$artefacto_ci" -eq 1 ]; then
  echo "   (modo --artefacto-ci: CI de GitHub Actions)"
  corridas="$(gh run list --workflow ci.yml --commit "$commit" --limit 20 \
    --json databaseId,conclusion,event,headBranch 2> /dev/null)" \
    || error "no pude consultar las corridas de GitHub (¿gh está autenticado?)"
  corrida="$(printf '%s' "$corridas" | python3 -I -c '
import json, sys
for c in json.load(sys.stdin):
    if c.get("event") == "push" and c.get("headBranch") == "main" and c.get("conclusion") == "success":
        print(c["databaseId"])
        break
')"
  [ -n "$corrida" ] || error "no hay una corrida del CI en verde (push a main) para $commit: no se despliega"
  echo "   corrida $corrida en verde"
fi

echo "== 3/5 Instalador del servidor = deploy/instalar.sh de ese commit"
"$AQUI/verificar-instalador.sh" --commit "$commit" --sha256 "$sha_instalador" \
  || error "el instalador del servidor no es el de $commit: actualizarlo antes de desplegar (ver deploy/LEEME.md), no se envió nada"

if [ "$artefacto_ci" -eq 0 ]; then
  echo "== 4/5 CI local en verde sobre ese commit"
  [ "$(git rev-parse HEAD)" = "$commit" ] \
    || error "HEAD no está en $commit: hacer checkout de ese commit antes de desplegar (no se envió nada)"
  [ -z "$(git status --porcelain)" ] \
    || error "el árbol de trabajo tiene cambios sin commitear: dejarlo limpio antes de desplegar (no se envió nada)"
  "$AQUI/ci.sh" || error "el CI local (scripts/ci.sh) no salió en verde para $commit: no se despliega"
  echo "   CI local OK"
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
if [ "$artefacto_ci" -eq 1 ]; then
  echo "== 5/5 Paquete: artefacto del CI de ese commit"
  gh run download "$corrida" --name "madypack-paquete-$commit" --dir "$tmp" > /dev/null 2>&1 \
    || error "no pude bajar el artefacto madypack-paquete-$commit (¿venció? el CI lo guarda 14 días; se puede volver a correr el CI de ese commit)"
  paquete="$tmp/madypack-backend-$commit.tar.gz"
  { [ -f "$paquete" ] && [ -f "$paquete.sha256" ]; } || error "el artefacto no trae madypack-backend-$commit.tar.gz y su .sha256"
  (cd "$tmp" && sha256sum -c --status "madypack-backend-$commit.tar.gz.sha256") \
    || error "el SHA256 del artefacto no coincide con su .sha256: no se despliega"
  echo "   SHA256 verificado"
else
  echo "== 5/5 Paquete armado localmente desde el commit (mismo formato que el CI)"
  mkdir "$tmp/paquete"
  "$AQUI/empaquetar.sh" "$commit" --salida "$tmp/paquete" > /dev/null \
    || error "no pude armar el paquete de $commit: no se despliega"
  paquete="$tmp/paquete/madypack-backend-$commit.tar.gz"
  (cd "$tmp/paquete" && sha256sum -c --status "madypack-backend-$commit.tar.gz.sha256") \
    || error "el SHA256 del paquete armado no coincide con su .sha256: no se despliega"
  echo "   SHA256 verificado"
fi

echo
echo "Se va a desplegar a PRODUCCIÓN:"
echo "   commit : $commit"
echo "   asunto : $(git log -1 --format='%s' "$commit")"
echo "   fecha  : $(git log -1 --format='%ci' "$commit")"
if [ "$artefacto_ci" -eq 1 ]; then
  echo "   CI     : corrida $corrida (verde, GitHub Actions)"
else
  echo "   CI     : scripts/ci.sh local en verde"
fi
echo "   SHA256 : $(cut -d' ' -f1 "$paquete.sha256")"
echo "   destino: deploy-madypack@$host:$puerto"
[ "$verificar_despues" -eq 0 ] || echo "   verificación: scripts/verificar-sitio.sh $url_sitio --produccion, antes y después"

if [ "$simular" -eq 1 ]; then
  echo
  echo "(--simular: no se pide confirmación ni se envía nada)"
  exit 0
fi

if [ "$verificar_despues" -eq 1 ]; then
  echo
  echo "== Línea base del sitio (solo lectura)"
  "$AQUI/verificar-sitio.sh" "$url_sitio" --produccion --linea-base \
    || error "la línea base del sitio no está bien: no se despliega (nada se envió)"
fi

echo
respuesta=""
read -r -p "Escribí DESPLEGAR para continuar: " respuesta || respuesta=""
if [ "$respuesta" != "DESPLEGAR" ]; then
  echo "Cancelado: no se envió nada." >&2
  exit 3
fi

set +e
"$AQUI/desplegar-staging.sh" "$paquete" --cuenta deploy-madypack \
  --sha256-instalador "$sha_instalador" --llave "$llave" --known-hosts "$known_hosts" --host "$host" --puerto "$puerto"
codigo=$?
set -e

if [ "$codigo" -eq 0 ] && [ "$verificar_despues" -eq 1 ]; then
  echo
  echo "== Verificación posterior del sitio (solo lectura)"
  if ! "$AQUI/verificar-sitio.sh" "$url_sitio" --produccion; then
    echo "desplegar-produccion: $commit quedó desplegado pero la verificación posterior FALLÓ: decidir el rollback" >&2
    exit 4
  fi
fi
if [ "$codigo" -eq 0 ]; then
  echo
  echo "Producción desplegada: $commit. Verificación (solo lectura, para DevOps):"
  echo "   readlink /opt/apache/madypack/current"
  echo "   systemctl status madypack.service"
  echo "   curl -s http://127.0.0.1:8001/api/health"
fi
exit "$codigo"
# SPDX-License-Identifier: AGPL-3.0-or-later
