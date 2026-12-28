# shellcheck shell=bash
# scripts/lib/estricto.sh
# Modo estricto del CI local (issue #493, épica mady#14). Se carga con `source`, no se ejecuta.
# Por defecto ci.sh omite shellcheck y eslint si faltan (desarrollo cotidiano). Con CI_ESTRICTO=1
# (lo usan scripts/pre-merge.sh y la evidencia previa a un merge) omitirlos es un error: así «verde»
# significa lo mismo en cualquier máquina.

# omitir_paso <qué> <motivo>: avisa que se omite y devuelve 0; en modo estricto, falla (devuelve 1).
omitir_paso() {
  local que="$1" motivo="$2"
  if [ "${CI_ESTRICTO:-0}" = "1" ]; then
    echo "ERROR (CI_ESTRICTO=1): no se puede omitir $que: $motivo" >&2
    return 1
  fi
  echo "   omitido ($que): $motivo"
  return 0
}
# SPDX-License-Identifier: AGPL-3.0-or-later
