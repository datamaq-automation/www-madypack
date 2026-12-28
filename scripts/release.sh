#!/usr/bin/env bash
# Prepara un release SIN desplegar (issue #494, épica mady#14): arma el paquete de un commit y escribe un
# INFORME.md con todo lo verificable (commit, hashes, PR incluidos, hash de la portada en modo «original»).
# No se conecta a ningún servidor, no pide credenciales, no hace push ni modifica el repo de trabajo.
#
# Uso: scripts/release.sh preparar [COMMIT] [--salida CARPETA] [--base RAMA]
#   COMMIT     commit a empaquetar (hash o rama). Por defecto origin/develop.
#   --salida   carpeta de salida. Por defecto <raíz>/salida-despliegue/release-<commit12> (ignorada por git).
#   --base     rama contra la que se listan los PR incluidos. Por defecto origin/main.
# Salida: el paquete (madypack-backend-<commit>.tar.gz y su .sha256) y INFORME.md. Sale con 0 si quedó escrito.
# Pasos siguientes (a mano, del dueño): scripts/desplegar-produccion.sh (staging o producción).
set -euo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RAIZ="$(cd "$AQUI/.." && pwd)"
cd "$RAIZ"

error() { echo "release: $*" >&2; exit 2; }

[ $# -ge 1 ] || error "falta el subcomando (uso: scripts/release.sh preparar [COMMIT])"
subcomando="$1"
shift
case "$subcomando" in
  preparar) ;;
  -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
  *) error "subcomando desconocido '$subcomando' (solo existe: preparar)" ;;
esac

commit_pedido="origin/develop"
salida=""
base="origin/main"
positional=0
while [ $# -gt 0 ]; do
  case "$1" in
    --salida) [ $# -ge 2 ] || error "--salida necesita una carpeta"; salida="$2"; shift 2 ;;
    --base) [ $# -ge 2 ] || error "--base necesita una rama"; base="$2"; shift 2 ;;
    -*) error "opción desconocida '$1'" ;;
    *) [ "$positional" -eq 0 ] || error "demasiados argumentos"; commit_pedido="$1"; positional=1; shift ;;
  esac
done

sha="$(git rev-parse --verify --quiet "${commit_pedido}^{commit}")" || error "'$commit_pedido' no es un commit"
git rev-parse --verify --quiet "${base}^{commit}" >/dev/null || error "'$base' no es una rama o commit"
[ -n "$salida" ] || salida="$RAIZ/salida-despliegue/release-${sha:0:12}"
mkdir -p "$salida"

"$AQUI/empaquetar.sh" "$sha" --salida "$salida" --permitir-sucio >/dev/null \
  || error "no pude armar el paquete de $sha"
nombre="madypack-backend-${sha}.tar.gz"
sha_paquete="$(cut -d' ' -f1 "$salida/$nombre.sha256")"
(cd "$salida" && sha256sum -c --status "$nombre.sha256") || error "el SHA256 del paquete no coincide con su .sha256"
sha_instalador="$(git show "$sha:deploy/instalar.sh" | sha256sum | cut -d' ' -f1)"

# Portada en modo «directo» (ES_WHATSAPP=true): se resuelven los bloques con el mismo awk de preparar-release.sh.
programa="$(git show "$sha:scripts/preparar-release.sh" \
  | sed -n "/awk -v modo=\"\$cta_modo\" '/,/^  ' \"\\\$archivo\"/p" | sed '1d;$d')"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
portada="no calculado (el commit no trae bloques mp-cta)"
if [ -n "$programa" ]; then
  printf '%s\n' "$programa" > "$tmp/bloques.awk"
  git show "$sha:public/index.html" > "$tmp/index.html"
  if awk -v modo=original -f "$tmp/bloques.awk" "$tmp/index.html" > "$tmp/original.html"; then
    portada="$(sha256sum "$tmp/original.html" | cut -d' ' -f1)"
  else
    portada="ERROR al resolver los bloques mp-cta"
  fi
fi
principal=""
if git cat-file -e "$base:public/index.html" 2>/dev/null; then
  principal="$(git show "$base:public/index.html" | sha256sum | cut -d' ' -f1)"
elif git cat-file -e "$base:frontend/index.html" 2>/dev/null; then
  principal="$(git show "$base:frontend/index.html" | sha256sum | cut -d' ' -f1)"
fi

{
  echo "# Informe del paquete · $(git log -1 --format='%h %s' "$sha")"
  echo
  echo "Generado por scripts/release.sh preparar el $(date -Iseconds). No se conectó a ningún servidor."
  echo
  echo "- **Commit:** \`$sha\` ($(git log -1 --format='%ci' "$sha"))"
  echo "- **Paquete:** \`$nombre\`"
  echo "- **SHA256 del paquete:** \`$sha_paquete\` (verificado contra su \`.sha256\`)"
  echo "- **SHA256 del instalador (deploy/instalar.sh del commit):** \`$sha_instalador\`"
  echo "  DevOps lo compara con \`sha256sum /usr/local/sbin/madypack-install\` del servidor antes de desplegar."
  echo "- **Portada en modo directo (ES_WHATSAPP=true):** \`$portada\`"
  echo "  Portada de \`$base\` sin resolver: \`$principal\` (difieren si hay cambios de portada en el release)."
  echo "- **Commits sobre \`$base\`:** $(git rev-list --count "$base..$sha")"
  echo
  echo "## PR incluidos (merges directos sobre \`$base\`)"
  git log --first-parent --merges --format='%s' "$base..$sha" \
    | sed -E 's/^Merge pull request #([0-9]+) from [^/]+\/(.*)$/- #\1 \2/' || true
  echo
  echo "## Qué NO verifica este informe"
  echo "- No corre \`scripts/ci.sh\`: usar \`scripts/pre-merge.sh\` o \`scripts/ci.sh\` (estricto) en un clon limpio de este commit."
  echo "- No prueba nada en un servidor ni en un navegador; no sabe si el instalador del servidor coincide."
  echo "- El diff completo de la portada, las migraciones y las variables nuevas: \`scripts/cuerpo-release.sh\` (issue #495)."
} > "$salida/INFORME.md"

echo "Paquete e informe listos en: $salida"
echo "  $nombre  (SHA256 $sha_paquete)"
echo "  INFORME.md"
# SPDX-License-Identifier: AGPL-3.0-or-later
