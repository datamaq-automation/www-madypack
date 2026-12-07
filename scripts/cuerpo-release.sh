#!/usr/bin/env bash
# Borrador del cuerpo del PR de release develop → main (issue #495, épica mady#14). Arma todo lo
# determinista desde git y deja marcas ⟦A COMPLETAR⟧ en lo que requiere criterio humano.
# Solo lee git: no hace push, no abre PR, no toca servidores ni ejecuta tests.
#
# Uso: scripts/cuerpo-release.sh [BASE] [CABEZA]      (por defecto origin/main origin/develop)
# Escribe el borrador por la salida estándar: scripts/cuerpo-release.sh > cuerpo.md
set -euo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RAIZ="$(cd "$AQUI/.." && pwd)"
cd "$RAIZ"

error() { echo "cuerpo-release: $*" >&2; exit 2; }
case "${1:-}" in -h|--help) sed -n '2,7p' "$0"; exit 0 ;; esac
[ $# -le 2 ] || error "demasiados argumentos (uso: scripts/cuerpo-release.sh [BASE] [CABEZA])"
base="${1:-origin/main}"
cabeza="${2:-origin/develop}"
git rev-parse --verify --quiet "${base}^{commit}" >/dev/null || error "'$base' no es un commit"
git rev-parse --verify --quiet "${cabeza}^{commit}" >/dev/null || error "'$cabeza' no es un commit"
rango="$base..$cabeza"
corto="$(git rev-parse --short "$cabeza")"
corto_base="$(git rev-parse --short "$base")"

# Líneas añadidas (sin el signo) de los archivos que coinciden con los patrones, entre base y cabeza.
agregadas() { git diff "$base" "$cabeza" -- "$@" | grep -E '^\+[^+]' | sed 's/^+//' || true; }
filtrar() { grep "$@" || true; }
codigo() { tr '`' "'" | awk '!visto[$0]++' | sed 's/^ *//; s/^/- `/; s/$/`/'; }
bloque() { local t; t="$(cat)"; if [ -n "$t" ]; then printf '%s\n' "$t"; else echo "- (ninguno)"; fi; }

echo "## Release: \`$cabeza\` ($corto) → \`$base\` ($corto_base)"
echo
echo "$(git rev-list --count "$rango") commits, $(git log --first-parent --merges --format=%s "$rango" | wc -l) PR, $(git diff --shortstat "$base" "$cabeza")."
echo "Con la configuración por defecto el visitante no ve cambios: ⟦A COMPLETAR: confirmar⟧"
echo
echo "### 1. PR incluidos, por tema (agrupados por el prefijo de la rama)"
git log --first-parent --merges --format='%s' "$rango" \
  | sed -nE 's/^Merge pull request #([0-9]+) from [^/]+\/(.*)$/\2 #\1/p' \
  | awk '{ split($1, p, "/"); print p[1] "\t- " $2 " " $1 }' | LC_ALL=C sort -s -t "$(printf '\t')" -k1,1 \
  | awk -F '\t' '$1 != anterior { if (NR > 1) print ""; print "**" $1 "**"; anterior = $1 } { print $2 }' || true
echo "⟦A COMPLETAR: una línea por PR importante y agrupar por tema de negocio si hace falta⟧"
echo
echo "**Commits que no entraron por un PR (scripts/commits-directos.sh):**"
"$AQUI/commits-directos.sh" "$base" "$cabeza" || true
echo
echo "### 2. Cambios públicos"
echo "Archivos del sitio que cambian (frontend/):"
git diff --name-only "$base" "$cabeza" -- frontend | sed 's/^/- /' | bloque
echo
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
programa="$(git show "$cabeza:deploy/instalar.sh" 2>/dev/null \
  | sed -n "/awk -v modo=\"\$cta_modo\" '/,/^  ' \"\\\$archivo\"/p" | sed '1d;$d')"
if [ -n "$programa" ] && git cat-file -e "$cabeza:frontend/index.html" 2>/dev/null; then
  printf '%s\n' "$programa" > "$tmp/bloques.awk"
  git show "$cabeza:frontend/index.html" > "$tmp/cabeza.html"
  git show "$base:frontend/index.html" > "$tmp/base.html" 2>/dev/null || : > "$tmp/base.html"
  awk -v modo=original -f "$tmp/bloques.awk" "$tmp/cabeza.html" > "$tmp/original.html"
  echo "Portada en modo directo (MADY_CTA_ASISTIDO=false) contra \`$base\`: $(diff "$tmp/base.html" "$tmp/original.html" | wc -l) líneas de diferencia (0 = idéntica)."
fi
echo "⟦A COMPLETAR: qué ve el visitante con la configuración por defecto, y qué queda apagado⟧"
echo
echo "### 3. Riesgos"
echo "**Migraciones de base (líneas nuevas con CREATE/ALTER/DROP):**"
agregadas 'backend/src/*.py' 'backend/src/**/*.sql' | filtrar -iE 'CREATE TABLE|ALTER TABLE|ADD COLUMN|DROP ' | codigo | bloque
echo "**Variables nuevas (plantillas):**"
agregadas backend/.env.example 'deploy/*.ejemplo' | filtrar -E '^#? ?[A-Z][A-Z0-9_]+=' | codigo | bloque
echo "**Dependencias (requirements):**"
agregadas 'backend/requirements*' | filtrar -vE '^\s*#|^\s*--hash|^\s*$' | codigo | bloque
echo "**Unidades systemd e instalador:**"
git diff --name-only "$base" "$cabeza" -- 'deploy/*.service' 'deploy/*.timer' deploy/instalar.sh | sed 's/^/- /' | bloque
echo "**Rutas HTTP nuevas:**"
agregadas 'backend/src/**/*.py' | filtrar -E '@(router|app)\.(get|post|put|delete|api_route)\(' | codigo | bloque
echo "⟦A COMPLETAR: riesgos de negocio, CSP, retención en modo real, cambios de servidor necesarios⟧"
echo
echo "### 4. Orden de despliegue y verificación"
echo "⟦A COMPLETAR: pasos y comprobaciones (curl -4, scripts/verificar-sitio.sh --produccion)⟧"
echo
echo "### 5. Rollback"
echo "Release anterior: \`$corto_base\`. ⟦A COMPLETAR: qué pasa con las migraciones⟧"
echo
echo "### 6. Verificación"
echo "⟦A COMPLETAR: resultado de scripts/pre-merge.sh o de CI_ESTRICTO=1 ./scripts/ci.sh en clon limpio de \`$corto\`: hash, fecha, resultado⟧"
echo
echo "### 7. Decisiones del dueño antes del merge"
echo "⟦A COMPLETAR⟧"
echo
echo "### No verificado (por defecto, hasta que se pruebe)"
echo "- Despliegue o staging con este código; el sitio en un navegador; las migraciones sobre una copia de la base de producción; la CSP y el vhost de producción."
# SPDX-License-Identifier: AGPL-3.0-or-later
