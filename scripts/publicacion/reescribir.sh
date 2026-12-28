#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# scripts/publicacion/reescribir.sh
# Reescribe el historial para publicar www-madypack (#514, opción D), sobre una COPIA del espejo.
# ESPEJO no se toca: la copia va a NUEVO (bare), sin refs/pull ni remotos (no se publican).
# Las reglas viven en REGLAS, fuera del repo (contienen lo que se borra); cada archivo es opcional:
#   reemplazos.txt     --replace-text de git filter-repo (literal==>reemplazo o regex:...==>...)
#   mailmap            --mailmap: correos de autor y committer → los públicos de cada persona
#   rutas-a-borrar.txt --invert-paths --paths-from-file: rutas que salen de todo el historial
# --neutralizar-referencias cambia «#N» de los mensajes por «www-madypack-anterior#N» (en el repo nuevo
# «#N» apuntaría a otro issue o PR). --hashes H1,H2 imprime la tabla viejo → nuevo de esos commits
# (por ejemplo las releases desplegadas); la tabla completa queda en NUEVO/filter-repo/commit-map.
# Uso: scripts/publicacion/reescribir.sh ESPEJO NUEVO REGLAS [--neutralizar-referencias] [--hashes H,...]
# No hace push. Códigos: 0 reescrito; 1 falló; 2 uso.
set -euo pipefail

[ $# -ge 3 ] || { sed -n 2,13p "$0" >&2; exit 2; }
espejo="$1"; nuevo="$2"; reglas="$3"; shift 3
neutralizar=0; hashes=""
while [ $# -gt 0 ]; do
  case "$1" in
    --neutralizar-referencias) neutralizar=1; shift ;;
    --hashes) [ $# -ge 2 ] || { echo "reescribir: --hashes necesita una lista" >&2; exit 2; }; hashes="$2"; shift 2 ;;
    *) echo "reescribir: opción desconocida '$1'" >&2; exit 2 ;;
  esac
done
command -v git-filter-repo >/dev/null 2>&1 || { echo "reescribir: falta git filter-repo" >&2; exit 2; }
git -C "$espejo" rev-parse --git-dir >/dev/null 2>&1 || { echo "reescribir: $espejo no es un repo" >&2; exit 2; }
[ -d "$reglas" ] || { echo "reescribir: no existe la carpeta de reglas $reglas" >&2; exit 2; }
[ ! -e "$nuevo" ] || { echo "reescribir: ya existe $nuevo" >&2; exit 2; }

git clone -q --mirror --no-local "$espejo" "$nuevo"
git -C "$nuevo" for-each-ref --format='delete %(refname)' refs/pull refs/remotes | git -C "$nuevo" update-ref --stdin
git -C "$nuevo" remote remove origin

argumentos=(--force)
[ ! -f "$reglas/reemplazos.txt" ] || argumentos+=(--replace-text "$reglas/reemplazos.txt")
[ ! -f "$reglas/mailmap" ] || argumentos+=(--mailmap "$reglas/mailmap")
[ ! -f "$reglas/rutas-a-borrar.txt" ] || argumentos+=(--invert-paths --paths-from-file "$reglas/rutas-a-borrar.txt")
if [ "$neutralizar" -eq 1 ]; then
  mensajes="$(mktemp)"
  trap 'rm -f "$mensajes"' EXIT
  printf '%s\n' 'regex:(?<![\w/#-])#([0-9]+)\b==>www-madypack-anterior#\1' > "$mensajes"
  argumentos+=(--replace-message "$mensajes")
fi
(cd "$nuevo" && git filter-repo "${argumentos[@]}" >/dev/null)

echo "Reescrito en $nuevo: $(git -C "$nuevo" rev-list --all --count) commits, $(git -C "$nuevo" for-each-ref | wc -l | tr -d ' ') refs."
echo "Tabla completa: $nuevo/filter-repo/commit-map"
if [ -n "$hashes" ]; then
  echo "Hash viejo → nuevo:"
  IFS=',' read -r -a lista <<<"$hashes"
  for corto in "${lista[@]}"; do
    largo="$(git -C "$espejo" rev-parse --verify --quiet "$corto^{commit}" || true)"
    nuevo_hash="$( [ -z "$largo" ] || awk -v h="$largo" '$1 == h { print $2 }' "$nuevo/filter-repo/commit-map")"
    echo "- $corto → ${nuevo_hash:-(no está en el espejo o se borró)}"
  done
fi
