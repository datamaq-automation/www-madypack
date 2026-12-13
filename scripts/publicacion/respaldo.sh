#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Respaldo previo a la reescritura del historial y al borrado del repo en GitHub (#514, opción D).
# Deja en DESTINO (fuera de git y de GitHub: tiene nombres de usuario y lo que se va a borrar):
#   - espejo.git: clon espejo con TODAS las refs, incluidas refs/pull/*;
#   - www-madypack-AAAAMMDD.bundle y su .sha256 (git bundle de todas las refs, verificado);
#   - prs.json e issues.json (todos, abiertos y cerrados, con sus comentarios) y conteos.txt.
# Solo lee GitHub: no hace push, no borra ni cambia nada remoto. Necesita gh autenticado y red.
# Uso: scripts/publicacion/respaldo.sh DESTINO [REPO]   (REPO por defecto: el de origin, OWNER/NOMBRE)
# Códigos: 0 respaldo verificado; 1 alguna verificación falló; 2 uso.
set -euo pipefail

[ $# -ge 1 ] && [ $# -le 2 ] || { sed -n 2,10p "$0" >&2; exit 2; }
destino="$1"
repo="${2:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}"
[ ! -e "$destino/espejo.git" ] || { echo "respaldo: ya existe $destino/espejo.git" >&2; exit 2; }
mkdir -p "$destino"
url="${MADY_RESPALDO_URL:-https://github.com/$repo.git}"

git clone -q --mirror "$url" "$destino/espejo.git"
# El espejo trae refs/pull/* si el servidor las publica (GitHub sí); se piden explícitas por si acaso.
git -C "$destino/espejo.git" fetch -q origin '+refs/pull/*:refs/pull/*' 2>/dev/null || true

bundle="$destino/www-madypack-$(date +%Y%m%d).bundle"
git -C "$destino/espejo.git" bundle create -q "$bundle" --all
git bundle verify -q "$bundle" >/dev/null
(cd "$destino" && sha256sum "$(basename "$bundle")" > "$(basename "$bundle").sha256")

# Exportes con la API REST, todas las páginas (--slurp: un arreglo de páginas). En issues.json también
# vienen los PR (la API los trata como issues): los conteos los separan.
for par in "prs.json:pulls?state=all" "issues.json:issues?state=all" \
  "comentarios.json:issues/comments?" "comentarios-revision.json:pulls/comments?"; do
  gh api --paginate --slurp "repos/$repo/${par#*:}&per_page=100" > "$destino/${par%%:*}"
done
contar() {  # contar ARCHIVO [issues|prs-en-issues|todo]
  python3 -c 'import json,sys
datos=[x for pagina in json.load(open(sys.argv[1])) for x in pagina]
modo=sys.argv[2]
if modo=="issues": datos=[x for x in datos if "pull_request" not in x]
print(len(datos))' "$1" "${2:-todo}"
}
refs_bundle="$(git bundle list-heads "$bundle" | wc -l)"
refs_espejo="$(git -C "$destino/espejo.git" for-each-ref | wc -l)"
pulls="$(git -C "$destino/espejo.git" for-each-ref refs/pull | wc -l)"
{
  echo "repo: $repo"
  echo "fecha: $(date -Iseconds)"
  echo "refs en el espejo: $refs_espejo (refs/pull: $pulls)"
  echo "refs en el bundle: $refs_bundle"
  echo "commits: $(git -C "$destino/espejo.git" rev-list --all --count)"
  echo "PR exportados: $(contar "$destino/prs.json")"
  echo "issues exportados (sin PR): $(contar "$destino/issues.json" issues)"
  echo "comentarios de issues y PR: $(contar "$destino/comentarios.json")"
  echo "comentarios de revisión: $(contar "$destino/comentarios-revision.json")"
  echo "bundle: $(cat "$bundle.sha256")"
} | tee "$destino/conteos.txt"
[ "$refs_bundle" -eq "$refs_espejo" ] || { echo "respaldo: el bundle no tiene todas las refs del espejo" >&2; exit 1; }
