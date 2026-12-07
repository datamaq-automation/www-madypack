# shellcheck shell=bash
# Coherencia del filtro del CTA entre el HTML publicado y el backend (épica #474; deploy/LEEME.md).
# Se carga con `source`; la usa scripts/verificar-sitio.sh. Solo compara lecturas públicas.
#
# coherencia_cta <texto de formulario-config.js> <código HTTP de GET /api/consultas>
# Imprime una línea «tipo<TAB>mensaje», con tipo ok, falla o info:
#   - el frontend publica ctaFiltro: 'true'|'false' (MADY_CTA_FILTRO, se aplica reinstalando);
#   - el backend responde 405 a GET /api/consultas si la ruta existe (CTA_FILTRO=true) y 404 si no
#     (false); GET no escribe nada. Si difieren, el visitante ve «Escribinos» sin ruta (front true,
#     backend false) o queda una ruta sin uso (front false, backend true).
#   - sin la clave ctaFiltro (release anterior al filtro) no se compara: info.
coherencia_cta() {
  local config="$1" codigo="$2" front back
  if [[ "$config" == *"__CTA_FILTRO__"* && "$config" != *"ctaFiltro: '"[tf]* ]]; then
    printf 'falla\tformulario-config.js publicado con __CTA_FILTRO__ sin reemplazar\n'
    return 0
  fi
  if [[ "$config" =~ ctaFiltro:\ \'(true|false)\' ]]; then
    front="${BASH_REMATCH[1]}"
  else
    printf 'info\tel sitio publicado no tiene el filtro del CTA (release anterior): no se compara con el backend\n'
    return 0
  fi
  case "$codigo" in
    405) back="true" ;;
    404) back="false" ;;
    *) printf 'falla\tGET /api/consultas dio %s (se esperaba 405 si el filtro está activo o 404 si no)\n' "${codigo:-sin respuesta}"; return 0 ;;
  esac
  if [ "$front" = "$back" ]; then
    printf 'ok\tfiltro del CTA coherente (MADY_CTA_FILTRO=%s, CTA_FILTRO=%s)\n' "$front" "$back"
  else
    printf 'falla\tfiltro del CTA incoherente: la página dice %s y el backend dice %s (activarlas juntas; deploy/LEEME.md)\n' "$front" "$back"
  fi
}
