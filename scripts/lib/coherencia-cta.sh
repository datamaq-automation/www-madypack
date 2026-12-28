# shellcheck shell=bash
# scripts/lib/coherencia-cta.sh
# Modo del CTA publicado (épica #474; deploy/LEEME.md).
# Modos (dueño, 06/12/2026): «directo» = false, el sitio actual; «asistido» = true, Escribinos y asistente.
# Se carga con `source`; la usa scripts/verificar-sitio.sh. Solo lee la página publicada.
#
# coherencia_cta <texto de formulario-config.js>
# Imprime una línea «tipo<TAB>mensaje», con tipo falla o info:
#   - un comodín __CTA_*__ sin reemplazar en la página es una falla;
#   - el frontend publica ctaAsistido: 'true'|'false' (es el inverso de ES_WHATSAPP); un release anterior
#     al renombre publica ctaFiltro, que se lee igual;
#   - POST /api/consultas se retiró (9c687a0, #124): el backend ya no tiene una lectura pública con la que
#     comparar, así que la coincidencia con ES_WHATSAPP del backend no se verifica desde afuera (info);
#   - sin ninguna de las dos claves (release anterior al CTA) tampoco se compara: info.
coherencia_cta() {
  local config="$1"
  if [[ "$config" =~ __CTA_(ASISTIDO|FILTRO)__ ]]; then
    local comodin="${BASH_REMATCH[0]}"
    if ! [[ "$config" =~ cta(Asistido|Filtro):\ \'[tf] ]]; then
      printf 'falla\tformulario-config.js publicado con %s sin reemplazar\n' "$comodin"
      return 0
    fi
  fi
  if [[ "$config" =~ (cta(Asistido|Filtro)):\ \'(true|false)\' ]]; then
    local clave="${BASH_REMATCH[1]}" valor="${BASH_REMATCH[3]}" es_whatsapp
    if [ "$valor" = true ]; then es_whatsapp=false; else es_whatsapp=true; fi
    printf 'info\tla página publica %s=%s (ES_WHATSAPP=%s); el backend ya no tiene una ruta pública para compararlo, así que la coincidencia no se verifica desde afuera\n' "$clave" "$valor" "$es_whatsapp"
  else
    printf 'info\tel sitio publicado no tiene el modo del CTA (release anterior): no se compara con el backend\n'
  fi
}
# SPDX-License-Identifier: AGPL-3.0-or-later
