# shellcheck shell=bash
# Coherencia del modo del CTA entre el HTML publicado y el backend (épica #474; deploy/LEEME.md).
# Modos (dueño, 06/12/2026): «directo» = false, el sitio actual; «asistido» = true, Escribinos y asistente.
# Se carga con `source`; la usa scripts/verificar-sitio.sh. Solo compara lecturas públicas.
#
# coherencia_cta <texto de formulario-config.js> <código HTTP de GET /api/consultas>
# Imprime una línea «tipo<TAB>mensaje», con tipo ok, falla o info:
#   - el frontend publica ctaAsistido: 'true'|'false' (es el inverso de ES_WHATSAPP, se aplica reinstalando); un
#     release anterior al renombre publica ctaFiltro, que se lee igual;
#   - el backend responde 405 a GET /api/consultas si la ruta existe (ES_WHATSAPP=false, Chatwoot) y 404
#     si no (ES_WHATSAPP=true); GET no escribe nada. Si difieren, el visitante ve «Escribinos» sin ruta (front true,
#     backend false) o queda una ruta sin uso (front false, backend true).
#   - sin ninguna de las dos claves (release anterior al CTA) no se compara: info.
coherencia_cta() {
  local config="$1" codigo="$2" front back
  if [[ "$config" =~ __CTA_(ASISTIDO|FILTRO)__ ]]; then
    local comodin="${BASH_REMATCH[0]}"
    if ! [[ "$config" =~ cta(Asistido|Filtro):\ \'[tf] ]]; then
      printf 'falla\tformulario-config.js publicado con %s sin reemplazar\n' "$comodin"
      return 0
    fi
  fi
  if [[ "$config" =~ cta(Asistido|Filtro):\ \'(true|false)\' ]]; then
    front="${BASH_REMATCH[2]}"
  else
    printf 'info\tel sitio publicado no tiene el modo del CTA (release anterior): no se compara con el backend\n'
    return 0
  fi
  case "$codigo" in
    405) back="true" ;;
    404) back="false" ;;
    *) printf 'falla\tGET /api/consultas dio %s (se esperaba 405 en modo asistido o 404 en modo directo)\n' "${codigo:-sin respuesta}"; return 0 ;;
  esac
  if [ "$front" = "$back" ]; then
    printf 'ok\tmodo del CTA coherente (ES_WHATSAPP=%s, ctaAsistido=%s)\n' "$([ "$front" = true ] && echo false || echo true)" "$front"
  else
    printf 'falla\tmodo del CTA incoherente: la página dice %s y el backend dice %s (activarlas juntas; deploy/LEEME.md)\n' "$front" "$back"
  fi
}
# SPDX-License-Identifier: AGPL-3.0-or-later
