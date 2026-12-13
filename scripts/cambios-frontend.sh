#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Lista lo que un PR cambia de lo que ve el público y de su guarda, entre la base y HEAD, con las
# líneas agregadas y borradas de cada archivo:
#   - todo frontend/, en los dos modos del CTA (incluidos los archivos exclusivos del modo filtro);
#   - la línea base de la guarda (backend/tests/frontend_baseline.json);
#   - los archivos de la guarda: este script, verificar-frontend-igual.sh, huella_frontend.py,
#     test_guarda_frontend.py y su test, y scripts/pre-merge.sh si el cambio toca líneas de frontend.
# Compara desde el ancestro común (BASE...HEAD): cuenta lo que trae el PR, no lo que avanzó la base.
# Corre sobre el repositorio del directorio actual (pre-merge.sh lo usa en su clon limpio). Solo lee git.
# Uso: scripts/cambios-frontend.sh [BASE]   (por defecto origin/develop)
# Códigos: 0 sin cambios; 1 hay cambios; 2 uso o referencia inválida.
set -euo pipefail

[ $# -le 1 ] || { sed -n 2,12p "$0" >&2; exit 2; }
base="${1:-origin/develop}"
git rev-parse --show-toplevel >/dev/null 2>&1 || { echo "cambios-frontend: no es un repositorio git" >&2; exit 2; }
git rev-parse --verify --quiet "$base^{commit}" >/dev/null || { echo "cambios-frontend: no existe la referencia: $base" >&2; exit 2; }
desde="$(git merge-base "$base" HEAD)" || { echo "cambios-frontend: $base y HEAD no tienen ancestro común" >&2; exit 2; }

LINEA_BASE="backend/tests/frontend_baseline.json"
PRE_MERGE="scripts/pre-merge.sh"
GUARDA=(
  scripts/cambios-frontend.sh
  scripts/verificar-frontend-igual.sh
  backend/tools/huella_frontend.py
  backend/tests/frontend/test_guarda_frontend.py
  backend/tests/deploy/test_cambios_frontend.py
)
# Archivos que solo se sirven con MADY_CTA_FILTRO=true (misma lista que backend/tools/huella_frontend.py).
SOLO_FILTRO_RE='^frontend/assets/(css/escribinos\.css|css/asistente\.css|js/asistente/)'

diferencias() { git -c core.quotePath=false diff --numstat --no-renames "$desde" HEAD -- "$@"; }

filas="$(diferencias frontend "$LINEA_BASE" "${GUARDA[@]}")"
# pre-merge.sh cuenta solo si las líneas que cambian mencionan el frontend (el bloque de la guarda).
if git diff --unified=0 "$desde" HEAD -- "$PRE_MERGE" | grep -E '^[-+][^-+]' | grep -qi 'frontend'; then
  filas="$(printf '%s\n%s' "$filas" "$(diferencias "$PRE_MERGE")" | sed '/^$/d')"
fi

corto="$(git rev-parse --short "$desde")"
if [ -z "$filas" ]; then
  echo "Frontend: sin cambios (contra $base, desde $corto)"
  exit 0
fi

cantidad="$(printf '%s\n' "$filas" | wc -l | tr -d ' ')"
[ "$cantidad" -eq 1 ] && palabra="archivo" || palabra="archivos"
echo "Frontend: $cantidad $palabra (contra $base, desde $corto)"
while IFS=$'\t' read -r mas menos ruta; do
  if [ "$mas" = "-" ]; then lineas="binario"; else lineas="+$mas -$menos"; fi
  if [ "$ruta" = "$LINEA_BASE" ]; then
    nota="línea base de la guarda, regenerada en este PR"
  elif [ "$ruta" = "frontend/index.html" ]; then
    nota="portada, con bloques de los dos modos"
  elif [[ "$ruta" =~ $SOLO_FILTRO_RE ]]; then
    nota="solo modo filtro"
  elif [[ "$ruta" == frontend/* ]]; then
    nota="común a los dos modos"
  else
    nota="guarda del frontend"
  fi
  echo "- $ruta ($lineas; $nota)"
done <<<"$filas"
exit 1
