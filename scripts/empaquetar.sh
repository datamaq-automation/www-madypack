#!/usr/bin/env bash
# Arma el MISMO paquete que el job "paquete" del CI (.github/workflows/ci.yml):
#   git archive del commit + VERSION con el commit + tar.gz + SHA256.
# Determinista: el mismo COMMIT da siempre el mismo SHA256 del .tar.gz, sin importar cuándo ni dónde se arme.
# Las fechas salen del commit (SOURCE_DATE_EPOCH), no del reloj; el orden y los dueños del tar son fijos.
# Uso: scripts/empaquetar.sh [COMMIT] [--salida CARPETA] [--permitir-sucio]
#   COMMIT           por defecto HEAD. Se resuelve a su hash completo.
#   --salida         carpeta de salida; por defecto <raíz>/salida-despliegue (ignorada por git).
#   --permitir-sucio no exige árbol limpio. OJO: el paquete sale del COMMIT, no del árbol de trabajo:
#                    los cambios sin commitear NO entran en el paquete.
# Sale con 0 si el paquete quedó escrito. No toca backend/.env ni datos: git archive solo incluye lo
# versionado.
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ"

commit_pedido="HEAD"
salida="$RAIZ/salida-despliegue"
permitir_sucio=0
while [ $# -gt 0 ]; do
  case "$1" in
    --salida)
      [ $# -ge 2 ] || { echo "empaquetar: --salida necesita una carpeta" >&2; exit 2; }
      salida="$2"
      shift 2
      ;;
    --permitir-sucio) permitir_sucio=1; shift ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    -*) echo "empaquetar: opción desconocida '$1'" >&2; exit 2 ;;
    *)
      [ "$commit_pedido" = "HEAD" ] || { echo "empaquetar: demasiados argumentos" >&2; exit 2; }
      commit_pedido="$1"
      shift
      ;;
  esac
done

if ! sha="$(git rev-parse --verify --quiet "${commit_pedido}^{commit}")"; then
  echo "empaquetar: '$commit_pedido' no es un commit" >&2
  exit 2
fi
if [ -n "$(git status --porcelain)" ]; then
  if [ "$permitir_sucio" -ne 1 ]; then
    echo "empaquetar: el árbol de trabajo tiene cambios sin commitear. Commitealos o usá --permitir-sucio." >&2
    exit 1
  fi
  echo "empaquetar: AVISO: hay cambios sin commitear; no entran en el paquete (sale de $sha)." >&2
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
git archive --format=tar "$sha" | tar -xf - -C "$tmp"
if [ -d "$tmp/static" ] && [ ! -e "$tmp/public/assets" ]; then
  mkdir -p "$tmp/public"
  mv "$tmp/static" "$tmp/public/assets"
fi
# Sin estos archivos el sitio sale sin estilos ni asistente (el instalador sirve desde public/assets/).
# Falla aca, antes de armar el tar, en vez de llegar a staging o producción con 404.
for requerido in public/assets/css/inicio.css public/assets/css/componentes.css public/assets/js/asistente/asistente.js; do
  [ -f "$tmp/$requerido" ] || { echo "empaquetar: falta $requerido en el paquete (¿static/ sin mover a public/assets?)" >&2; exit 1; }
done
printf '%s\n' "$sha" > "$tmp/VERSION"
# SHA256 del instalador del propio release (deploy/instalar.sh): DevOps lo compara con el instalador que corre
# en el servidor antes de reemplazarlo (Issue #68). Va dentro del paquete y en la salida.
[ -f "$tmp/deploy/instalar.sh" ] || { echo "empaquetar: falta deploy/instalar.sh en el commit" >&2; exit 1; }
(cd "$tmp" && sha256sum deploy/instalar.sh > instalador.sha256)
# LASTMOD: fecha real del último commit que tocó cada página HTML de public/ (las fijas y las páginas
# internas publicadas, que se generan y se commitean ahí). Para el lastmod del sitemap.
# El archivo no se versiona; el generador de indexación lo lee del release. Sin él, no hay lastmod.
: > "$tmp/LASTMOD"
for ruta in $(git ls-tree --name-only "$sha" public/ | grep -E '\.html$'); do
  pagina="${ruta#public/}"
  fecha="$(git log -1 --format=%cs "$sha" -- "$ruta")"
  [ -z "$fecha" ] || printf '%s %s\n' "$pagina" "$fecha" >> "$tmp/LASTMOD"
done

nombre="madypack-backend-${sha}.tar.gz"
mkdir -p "$salida"
# Determinista: fecha del commit en todas las entradas, orden por nombre,
# dueño 0:0 numérico y gzip -n (sin nombre ni fecha en la cabecera). Sin esto, el tar lleva el mtime
# del momento en que se armó y el SHA256 cambia en cada corrida aunque el contenido sea el mismo.
epoch="$(git log -1 --format=%ct "$sha")"
tar --sort=name --owner=0 --group=0 --numeric-owner --mtime="@$epoch" -cf - -C "$tmp" . \
  | gzip -n > "$salida/$nombre"
(cd "$salida" && sha256sum "$nombre" > "$nombre.sha256")

echo "Paquete listo: $salida/$nombre"
echo "Commit: $sha"
echo "SHA256: $(cut -d' ' -f1 "$salida/$nombre.sha256")"
echo "SHA256 instalador (deploy/instalar.sh): $(cut -d' ' -f1 "$tmp/instalador.sha256")"
# SPDX-License-Identifier: AGPL-3.0-or-later
