#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Compara el frontend servido (modo MADY_CTA_FILTRO=false) de HEAD contra una referencia de git
# (etiqueta, rama o hash, p. ej. origin/main): la salida sirve para el cuerpo del PR develop → main
# («frontend sin cambios: verificado»). Solo lee: exporta la referencia a un directorio temporal.
# Uso: scripts/verificar-frontend-igual.sh <ref>      Códigos: 0 igual, 1 diferencias, 2 uso.
set -euo pipefail
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ $# -eq 1 ] || { sed -n 2,6p "$0" >&2; exit 2; }
ref="$1"
git -C "$RAIZ" rev-parse --verify --quiet "$ref^{commit}" >/dev/null || { echo "no existe la referencia: $ref" >&2; exit 2; }
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
git -C "$RAIZ" archive "$ref" frontend deploy/instalar.sh 2>/dev/null | tar -x -C "$tmp" \
  || git -C "$RAIZ" archive "$ref" frontend | tar -x -C "$tmp"
echo "Frontend servido en modo original: HEAD ($(git -C "$RAIZ" rev-parse --short HEAD)) contra $ref ($(git -C "$RAIZ" rev-parse --short "$ref"))"
python3 "$RAIZ/backend/tools/huella_frontend.py" --comparar "$tmp"
