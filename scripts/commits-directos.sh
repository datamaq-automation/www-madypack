#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Commits directos en la primera línea de una rama (develop o main): los que no son el merge de un PR.
# Hasta que el repo sea público los colaboradores tienen escritura y GitHub no protege ramas en un repo
# privado de cuenta personal (dueño, 07/12/2026, opción C): un push directo no pasa por pre-merge.sh.
# Recorre BASE..CABEZA con --first-parent. Es merge de PR un commit con dos padres cuyo asunto empieza
# con «Merge pull request #N»; todo lo demás es directo (también un squash o un «(#N)» escrito a mano).
# Por cada commit directo: hash, fecha, autor (nombre, sin correo) y si toca public/. Solo lee git.
# Uso: scripts/commits-directos.sh [BASE] [CABEZA]   (por defecto origin/main origin/develop)
# Códigos: 0 ninguno; 1 hay commits directos, ninguno toca public/; 4 alguno toca public/; 2 uso.
set -euo pipefail

[ $# -le 2 ] || { sed -n 2,9p "$0" >&2; exit 2; }
base="${1:-origin/main}"
cabeza="${2:-origin/develop}"
for ref in "$base" "$cabeza"; do
  git rev-parse --verify --quiet "$ref^{commit}" >/dev/null \
    || { echo "commits-directos: no existe la referencia: $ref" >&2; exit 2; }
done

directos=()
while IFS=$'\t' read -r hash padres asunto; do
  [ -n "$hash" ] || continue
  read -ra padres_arr <<< "$padres"
  if [ "${#padres_arr[@]}" -eq 2 ] && [[ "$asunto" =~ ^Merge\ pull\ request\ \#[0-9]+ ]]; then continue; fi
  directos+=("$hash")
done < <(git log --first-parent --format='%H%x09%P%x09%s' "$base..$cabeza")

if [ "${#directos[@]}" -eq 0 ]; then
  echo "Commits directos en $base..$cabeza: ninguno (todo entró por PR)"
  exit 0
fi

codigo=1
echo "Commits directos en $base..$cabeza: ${#directos[@]} (no entraron por un PR)"
for hash in "${directos[@]}"; do
  # Un merge directo (dos padres) cambia lo que trae su segundo padre: se compara contra el primero.
  if [ -n "$(git diff --name-only "$hash^1" "$hash" -- public)" ]; then
    toca="sí"
    codigo=4
  else
    toca="no"
  fi
  git log -1 --format="- %h %ad %an: %s (toca public/: $toca)" --date=short "$hash"
done
exit "$codigo"
