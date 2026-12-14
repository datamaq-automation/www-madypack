#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Verificación previa al merge de un PR a develop (issue #493, épica mady#14); lee los checks de GitHub Actions del PR.
# Clona el repo limpio, trae la cabeza del PR, la fusiona con la base (como lo haría el merge),
# corre scripts/ci.sh en modo estricto (CI_ESTRICTO=1: no omite shellcheck ni eslint), mide las líneas
# cambiadas y comprueba base y estado. Al final imprime un bloque de evidencia para pegar en el PR.
# No hace push, no mergea, no toca servidores ni deja nada en el repo de trabajo.
#
# Uso: scripts/pre-merge.sh NUMERO_DE_PR [--base RAMA]
#   --base RAMA   rama base esperada (por defecto develop). Un PR con otra base falla.
# Requiere: gh (autenticado), git, y lo que pide ci.sh. Si Node está instalado y el clon no trae
# node_modules, corre `npm ci --ignore-scripts` en el clon (necesita red).
# Códigos de salida: 0 = listo para mergear; 1 = alguna condición falló (la evidencia lo dice);
#   2 = argumentos inválidos.
set -euo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RAIZ="$(cd "$AQUI/.." && pwd)"
LIMITE_LINEAS=400

error() { echo "pre-merge: $*" >&2; exit 2; }

pr=""
base_esperada="develop"
forzar_ci=0
while [ $# -gt 0 ]; do
  case "$1" in
    --base) [ $# -ge 2 ] || error "--base necesita una rama"; base_esperada="$2"; shift 2 ;;
    --forzar-ci) forzar_ci=1; shift ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    -*) error "opción desconocida '$1'" ;;
    *) [ -z "$pr" ] || error "demasiados argumentos"; pr="$1"; shift ;;
  esac
done
[[ "$pr" =~ ^[0-9]+$ ]] || error "falta el número del PR (uso: scripts/pre-merge.sh NUMERO)"
for comando in gh git; do
  command -v "$comando" >/dev/null 2>&1 || error "falta el comando '$comando'"
done

cd "$RAIZ"
datos="$(gh pr view "$pr" --json state,baseRefName,headRefOid,title,additions,deletions \
  --jq '[.state, .baseRefName, .headRefOid, (.additions + .deletions | tostring), .title] | @tsv')" \
  || error "no pude leer el PR $pr con gh"
IFS=$'\t' read -r estado base cabeza lineas titulo <<<"$datos"

fallas=()
[ "$estado" = "OPEN" ] || fallas+=("el PR no está abierto ($estado)")
[ "$base" = "$base_esperada" ] || fallas+=("la base es '$base', se esperaba '$base_esperada'")
[ "$lineas" -lt "$LIMITE_LINEAS" ] || fallas+=("$lineas líneas cambiadas (límite: menos de $LIMITE_LINEAS)")

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
clon="$tmp/clon"
git clone -q "$(git remote get-url origin)" "$clon"
git -C "$clon" fetch -q origin "pull/$pr/head" || error "no pude traer la cabeza del PR $pr"
git -C "$clon" checkout -q --detach "$cabeza"
cabeza_tree="$(git -C "$clon" rev-parse "${cabeza}^{tree}")"
mergeable="si"
if ! git -C "$clon" -c user.name=pre-merge -c user.email=pre-merge@localhost \
  merge -q --no-edit "origin/$base" >/dev/null 2>&1; then
  mergeable="no"
  fallas+=("no se fusiona limpio con origin/$base")
fi

# Checks de GitHub Actions del PR (ítem d, #493): todos en «pass» o «skipping», y los obligatorios
# en «pass». «pending» o «fail» bloquean. Si gh no devuelve nada, también bloquea.
REQUERIDOS_CI=("ruff, mypy y pytest" "lint, tipos y frontend" "gitleaks")
checks="$(gh pr checks "$pr" --json name,bucket --jq '.[] | "\(.bucket)\t\(.name)"' 2>/dev/null || true)"
if [ -z "$checks" ]; then
  fallas+=("no hay checks de GitHub Actions para el PR (o gh no los devolvió)")
else
  while IFS=$'\t' read -r bucket nombre_check; do
    case "$bucket" in
      pass|skipping) ;;
      *) fallas+=("check '$nombre_check' en '$bucket' (debe estar en pass)") ;;
    esac
  done <<<"$checks"
  for requerido in "${REQUERIDOS_CI[@]}"; do
    grep -qxF "pass"$'\t'"$requerido" <<<"$checks" || fallas+=("falta el check '$requerido' en pass")
  done
fi

resultado_ci="no se corrió"
if [ "$mergeable" = "si" ]; then
  merge_tree="$(git -C "$clon" rev-parse "HEAD^{tree}")"
  if [ "$forzar_ci" -eq 0 ] && [ "$cabeza_tree" = "$merge_tree" ] && [ "${#fallas[@]}" -eq 0 ]; then
    resultado_ci="verde (validado en GitHub Actions sobre árbol idéntico)"
  else
    if [ -d "$RAIZ/.venv" ] && [ -f "$RAIZ/.venv/.instalado-requirements-dev.txt" ] &&
       cmp -s "$RAIZ/requirements/requirements-dev.txt" "$clon/requirements/requirements-dev.txt" &&
       cmp -s "$RAIZ/requirements/requirements-pip.txt" "$clon/requirements/requirements-pip.txt"; then
      ln -s "$RAIZ/.venv" "$clon/.venv"
    fi
    if [ ! -d "$clon/scripts/node/node_modules" ] && [ -d "$RAIZ/scripts/node/node_modules" ] &&
       cmp -s "$RAIZ/scripts/node/package-lock.json" "$clon/scripts/node/package-lock.json"; then
      ln -s "$RAIZ/scripts/node/node_modules" "$clon/scripts/node/node_modules"
    elif [ ! -d "$clon/scripts/node/node_modules" ] && command -v node >/dev/null 2>&1; then
      (cd "$clon" && npm ci --prefix scripts/node --ignore-scripts --silent) || fallas+=("npm ci falló en el clon")
    fi
    if (cd "$clon" && CI_ESTRICTO=1 ./scripts/ci.sh) > "$tmp/ci.log" 2>&1; then
      resultado_ci="verde ($(grep -Eo '[0-9]+ passed' "$tmp/ci.log" | tail -1))"
    else
      resultado_ci="ROJO (últimas líneas abajo)"
      fallas+=("scripts/ci.sh estricto falló")
      tail -15 "$tmp/ci.log" >&2
    fi
  fi
fi

veredicto="LISTO PARA MERGEAR"
[ "${#fallas[@]}" -eq 0 ] || veredicto="NO MERGEAR"
echo
echo "### Evidencia previa al merge (scripts/pre-merge.sh)"
echo "- PR: #$pr — $titulo"
echo "- Cabeza verificada: $cabeza (fusionada con origin/$base en un clon limpio)"
echo "- Fecha: $(date -Iseconds)"
echo "- Base: $base · Líneas cambiadas: $lineas (límite: menos de $LIMITE_LINEAS) · Fusiona limpio: $mergeable"
echo "- ci.sh estricto (CI_ESTRICTO=1): $resultado_ci"
echo "- Veredicto: $veredicto"
for f in "${fallas[@]}"; do echo "  - FALLA: $f"; done
[ "${#fallas[@]}" -eq 0 ]
