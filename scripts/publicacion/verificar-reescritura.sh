#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# scripts/publicacion/verificar-reescritura.sh
# Verifica el historial reescrito por reescribir.sh antes de subirlo (#514, opción D). Solo lee.
#   1. gitleaks sobre todo NUEVO (git --redact, allowlist de .gitleaks.toml). Sin gitleaks falla, salvo --sin-gitleaks.
#   2. Ningún literal de REGLAS/reemplazos.txt (las líneas regex: se saltean) en el historial de NUEVO.
#   3. Ningún correo viejo de REGLAS/mailmap en autor, committer ni tagger.
#   4. Ninguna ruta de REGLAS/rutas-a-borrar.txt en el historial de NUEVO.
#   5. Para main y develop: el árbol de la punta nueva es igual al de la vieja, salvo las rutas borradas
#      y los archivos que tenían un literal reemplazado.
#   6. Por cada punta nueva: un clon de NUEVO (con origin/main y origin/develop), npm ci --ignore-scripts si
#      hay package-lock.json, y CI (por defecto CI_ESTRICTO=1 ./scripts/ci.sh; --ci CMD).
# Uso: scripts/publicacion/verificar-reescritura.sh ORIGINAL NUEVO REGLAS [--sin-gitleaks] [--ci CMD]
# Códigos: 0 todo verificado; 1 alguna verificación falló; 2 uso.
set -euo pipefail

[ $# -ge 3 ] || { sed -n 2,11p "$0" >&2; exit 2; }
original="$1"; nuevo="$2"; reglas="$3"; shift 3
con_gitleaks=1; ci="CI_ESTRICTO=1 ./scripts/ci.sh"
while [ $# -gt 0 ]; do
  case "$1" in
    --sin-gitleaks) con_gitleaks=0; shift ;;
    --ci) [ $# -ge 2 ] || exit 2; ci="$2"; shift 2 ;;
    *) echo "verificar-reescritura: opción desconocida '$1'" >&2; exit 2 ;;
  esac
done
for r in "$original" "$nuevo"; do
  git -C "$r" rev-parse --git-dir >/dev/null 2>&1 || { echo "verificar-reescritura: $r no es un repo" >&2; exit 2; }
done

fallas=0
ok() { echo "ok: $*"; }
mal() { echo "FALLA: $*"; fallas=$((fallas + 1)); }
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

if [ "$con_gitleaks" -eq 0 ]; then
  echo "AVISO: gitleaks no se corrió (--sin-gitleaks)"
elif ! command -v gitleaks >/dev/null 2>&1; then
  mal "falta gitleaks (instalación sin sudo: docs/guias/publicacion-reescritura.md)"
elif gitleaks git --redact --no-banner -c "$(dirname "$0")/../../.gitleaks.toml" "$nuevo" > "$tmp/gitleaks.txt" 2>&1; then
  ok "gitleaks sin hallazgos"
else
  mal "gitleaks encontró hallazgos (salida con --redact en $tmp, se borra al salir)"; tail -5 "$tmp/gitleaks.txt"
fi

git -C "$nuevo" log --all -p --format='%B' > "$tmp/historial.txt"
: > "$tmp/literales.txt"
if [ -f "$reglas/reemplazos.txt" ]; then
  n=0
  while IFS= read -r linea; do
    [[ -z "$linea" || "$linea" == regex:* ]] && continue
    literal="${linea%%==>*}"; literal="${literal#literal:}"
    printf '%s\n' "$literal" >> "$tmp/literales.txt"
    if grep -qF -- "$literal" "$tmp/historial.txt"; then n=$((n + 1)); fi
  done < "$reglas/reemplazos.txt"
  if [ "$n" -eq 0 ]; then ok "ningún literal de reemplazos.txt en el historial"; else mal "$n literales siguen en el historial"; fi
fi
if [ -f "$reglas/mailmap" ]; then
  git -C "$nuevo" log --all --format='%ae%n%ce' | sort -u > "$tmp/correos.txt"
  git -C "$nuevo" for-each-ref --format='%(taggeremail)' refs/tags | tr -d '<>' >> "$tmp/correos.txt"
  viejos="$(grep -oE '<[^>]+>[[:space:]]*$' "$reglas/mailmap" | tr -d '<> \t' | sort -u)"
  n="$(printf '%s\n' "$viejos" | sed '/^$/d' | grep -cxF -f - "$tmp/correos.txt" || true)"
  if [ "$n" -eq 0 ]; then ok "ningún correo viejo del mailmap en los metadatos"; else mal "$n correos viejos siguen en los metadatos"; fi
fi
if [ -f "$reglas/rutas-a-borrar.txt" ]; then
  git -C "$nuevo" log --all --format= --name-only | sort -u > "$tmp/rutas.txt"
  n="$(sed '/^$/d' "$reglas/rutas-a-borrar.txt" | grep -cxF -f - "$tmp/rutas.txt" || true)"
  if [ "$n" -eq 0 ]; then ok "ninguna ruta borrada en el historial"; else mal "$n rutas borradas siguen en el historial"; fi
fi

for rama in main develop; do
  git -C "$nuevo" rev-parse --verify --quiet "refs/heads/$rama" >/dev/null || { mal "falta la rama $rama en $nuevo"; continue; }
  git -C "$original" archive "refs/heads/$rama" | (mkdir -p "$tmp/viejo-$rama" && tar -x -C "$tmp/viejo-$rama")
  git -C "$nuevo" archive "refs/heads/$rama" | (mkdir -p "$tmp/nuevo-$rama" && tar -x -C "$tmp/nuevo-$rama")
  distintas="$(LC_ALL=C diff -rq "$tmp/viejo-$rama" "$tmp/nuevo-$rama" || true)"
  inesperadas=0
  while IFS= read -r d; do
    [ -n "$d" ] || continue
    if [[ "$d" =~ ^Files\ (.+)\ and\ .+\ differ$ ]]; then
      completa="${BASH_REMATCH[1]}"
    elif [[ "$d" =~ ^Only\ in\ (.+):\ (.+)$ ]]; then
      completa="${BASH_REMATCH[1]}/${BASH_REMATCH[2]}"
    else
      completa="$d"
    fi
    ruta="${completa#"$tmp/viejo-$rama/"}"; ruta="${ruta#"$tmp/nuevo-$rama/"}"
    d="${d//"$tmp/"/}"
    if [ -f "$reglas/rutas-a-borrar.txt" ] && grep -qxF -- "$ruta" "$reglas/rutas-a-borrar.txt"; then continue; fi
    # Archivo redactado: la versión vieja tenía algún literal de reemplazos.txt.
    if [[ "$d" == Files* ]] && [ -s "$tmp/literales.txt" ] \
      && grep -qF -f "$tmp/literales.txt" -- "$tmp/viejo-$rama/$ruta"; then continue; fi
    echo "  inesperado: $d"; inesperadas=$((inesperadas + 1))
  done <<<"$distintas"
  if [ "$inesperadas" -eq 0 ]; then ok "árbol de $rama igual al original salvo lo borrado y redactado"; else mal "$inesperadas diferencias inesperadas en $rama"; fi
  rutas_home="$(grep -rnE '/home/[A-Za-z0-9._-]+/' "$tmp/nuevo-$rama" --exclude="vhost-produccion.conf.ejemplo" || true)"
  if [ -z "$rutas_home" ]; then ok "sin rutas /home/ personales en el árbol de $rama"; else mal "rutas /home/ personales encontradas en $rama"; fi
  # El CI corre en un clon normal de NUEVO (no en el archivo): trae origin/main y origin/develop como un
  # clon de verdad. Las dependencias de node se instalan en ese clon temporal (se borra al salir).
  ci_dir="$tmp/clon-$rama"
  if ! git clone -q --no-local --branch "$rama" "$nuevo" "$ci_dir" 2> "$tmp/clon-$rama.log"; then
    mal "no se pudo clonar la punta nueva de $rama"; continue
  fi
  if [ -f "$ci_dir/scripts/node/package-lock.json" ] \
    && ! (cd "$ci_dir" && npm ci --prefix scripts/node --ignore-scripts --no-audit --no-fund) > "$tmp/npm-$rama.log" 2>&1; then
    mal "npm ci en la punta nueva de $rama"; tail -5 "$tmp/npm-$rama.log"; continue
  fi
  if (cd "$ci_dir" && bash -c "$ci") > "$tmp/ci-$rama.log" 2>&1; then
    ok "CI en la punta nueva de $rama"
  else
    mal "CI en la punta nueva de $rama"; tail -5 "$tmp/ci-$rama.log"
  fi
done

if [ "$fallas" -eq 0 ]; then echo "Verificación completa: sin fallas."; else echo "Verificación: $fallas fallas."; fi
[ "$fallas" -eq 0 ]
