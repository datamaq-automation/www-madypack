#!/usr/bin/env bash
# Auditoría opcional de dependencias y secretos (issue #494/#240; hallazgo 5 de la revisión de CI_ESTRICTO).
# Reproduce los dos jobs informativos de .github/workflows/ci.yml (Actions está apagado desde el 22/11/2026):
#   - pip-audit sobre backend/requirements.txt (los pins traen hashes: no instala nada);
#   - gitleaks sobre el historial del repo, con --redact (nunca imprime el valor de un secreto).
# NO forma parte de scripts/ci.sh ni del pre-merge: es opt-in y necesita red (pip-audit consulta
# bases de vulnerabilidades). No instala herramientas ni modifica el repo.
#
# Uso: scripts/auditoria.sh [--estricto]
#   Por defecto es informativa: sale con 0 aunque haya hallazgos o falten herramientas.
#   --estricto  sale con 1 si hay hallazgos o si falta alguna de las dos herramientas.
# Instalar las herramientas (a mano): pip install pip-audit==2.10.1 ; gitleaks 8.30.1 (binario de GitHub).
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ"

estricto=0
case "${1:-}" in
  "") ;;
  --estricto) estricto=1 ;;
  -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
  *) echo "auditoria: argumento desconocido '$1' (opciones: --estricto)" >&2; exit 2 ;;
esac
[ $# -le 1 ] || { echo "auditoria: demasiados argumentos" >&2; exit 2; }

problemas=0
resumen=()

echo "== pip-audit (requirements/requirements.txt)"
if command -v pip-audit >/dev/null 2>&1; then
  if pip-audit --requirement requirements/requirements.txt --no-deps --disable-pip; then
    resumen+=("pip-audit: sin vulnerabilidades conocidas")
  else
    resumen+=("pip-audit: HALLAZGOS (ver arriba)")
    problemas=$((problemas + 1))
  fi
else
  echo "   no está instalado (pip install pip-audit==2.10.1)"
  resumen+=("pip-audit: no se corrió (no está instalado)")
  problemas=$((problemas + 1))
fi

echo "== gitleaks (historial del repo, valores ocultos)"
if command -v gitleaks >/dev/null 2>&1; then
  if gitleaks git --no-banner --redact --exit-code 1 .; then
    resumen+=("gitleaks: sin secretos en el historial")
  else
    resumen+=("gitleaks: HALLAZGOS (ver arriba; los valores van ocultos)")
    problemas=$((problemas + 1))
  fi
else
  echo "   no está instalado (binario 8.30.1 de https://github.com/gitleaks/gitleaks/releases)"
  resumen+=("gitleaks: no se corrió (no está instalado)")
  problemas=$((problemas + 1))
fi

echo
echo "== Resumen de la auditoría (informativa)"
printf '  - %s\n' "${resumen[@]}"
if [ "$estricto" -eq 1 ] && [ "$problemas" -gt 0 ]; then
  exit 1
fi
exit 0
# SPDX-License-Identifier: AGPL-3.0-or-later
