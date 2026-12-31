#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# scripts/preparar-release.sh
# Prepara un release extraído en MADY_RELEASE_TMP sin privilegios root:
#   - resuelve bloques mp-cta, __VERSION__ y consola de despliegue en HTML;
#   - genera indexación (robots.txt, sitemap.xml, noindex) vía CLI;
#   - inyecta parámetros públicos en medicion-config.js y formulario-config.js;
#   - versiona por contenido, calcula csp-importmap.txt y arma csp-politica.txt (CSP de esta versión).
set -euo pipefail

die() { echo "preparar-release: $*" >&2; exit 1; }

tmp="${MADY_RELEASE_TMP:-}"
commit="${MADY_COMMIT:-}"
[ -n "$tmp" ] && [ -d "$tmp" ] || die "MADY_RELEASE_TMP debe apuntar al directorio temporal del release"
[[ "$commit" =~ ^[0-9a-f]{40}$ ]] || die "MADY_COMMIT debe ser un hash de 40 caracteres hexadecimales"

MADY_PYTHON="${MADY_PYTHON:-python3.12}"
MADY_RAMA="${MADY_RAMA:-develop}"
MADY_CONSOLA="${MADY_CONSOLA:-1}"
fecha_despliegue="${MADY_DESPLIEGUE:-$(TZ="America/Argentina/Buenos_Aires" date +'%Y-%m-%dT%H:%M:%S-03:00')}"
INDEXABLE="${INDEXABLE:-false}"
ES_WHATSAPP="${ES_WHATSAPP:-true}"
if [ "$ES_WHATSAPP" = "true" ]; then cta_asistido="false"; else cta_asistido="true"; fi

version_estaticos="${commit:0:12}"
version_estaticos="${version_estaticos:-dev}"
commit_consola="${commit:-dev}"

cta_modo="directo"
if [ "$cta_asistido" = "true" ]; then cta_modo="asistido"; fi

resolver_bloques_cta() {
  local archivo="$1" salida
  salida="$(mktemp "${archivo}.XXXXXX")"
  awk -v modo="$cta_modo" '
    function normal(m) { return m == "original" ? "directo" : (m == "filtro" ? "asistido" : m) }
    /^[[:space:]]*(<!-- |[/][*] )mp-cta:(directo|asistido|original|filtro)( -->| [*][/])[[:space:]]*$/ {
      if (dentro) { exit 2 }
      nombre = $0; sub(/^.*mp-cta:/, "", nombre); sub(/ .*$/, "", nombre)
      dentro = 1; copiar = (normal(nombre) == normal(modo)); next
    }
    /^[[:space:]]*(<!-- |[/][*] )[/]mp-cta( -->| [*][/])[[:space:]]*$/ {
      if (!dentro) { exit 2 }
      dentro = 0; copiar = 1; next
    }
    /mp-cta:/ { exit 2 }
    { if (!dentro || copiar) print }
    END { if (dentro) exit 2 }
  ' "$archivo" > "$salida" || { rm -f "$salida"; die "bloques mp-cta mal formados en $archivo"; }
  cat "$salida" > "$archivo" || { rm -f "$salida"; die "no se pudo escribir $archivo"; }
  rm -f "$salida"
}

verificar_marcadores_cta() {
  local archivo="$1" invalidas
  invalidas="$(grep -nE 'mp-cta' "$archivo" \
    | grep -vE '^[0-9]+:[[:space:]]*(<!-- |/\* )(mp-cta:(directo|asistido|original|filtro)|/mp-cta)( -->| \*/)[[:space:]]*$' || true)"
  [ -z "$invalidas" ] || die "marcador mp-cta inválido en ${archivo#"$tmp"/} (línea: ${invalidas%%$'\n'*})"
}

while IFS= read -r -d '' archivo_html; do
  verificar_marcadores_cta "$archivo_html"
  resolver_bloques_cta "$archivo_html"
  sed -i "s/__VERSION__/${version_estaticos}/g" "$archivo_html"
  if [ "$MADY_CONSOLA" = "0" ]; then
    sed -i '/<!-- CONSOLA_DESPLIEGUE -->/,/<!-- \/CONSOLA_DESPLIEGUE -->/d' "$archivo_html"
    sed -i "s|<script>console\.info({commit: '__COMMIT__', rama: '__RAMA__', desplegado: '__DESPLIEGUE__'});</script>||g" "$archivo_html"
  else
    sed -i \
      -e "s|__COMMIT__|${commit_consola}|g" \
      -e "s|__RAMA__|${MADY_RAMA}|g" \
      -e "s|__DESPLIEGUE__|${fecha_despliegue}|g" \
      "$archivo_html"
  fi
done < <(find "$tmp" -type f -name "*.html" -print0)

export INDEXABLE
PYTHONPATH="$tmp" "$MADY_PYTHON" -m src.infrastructure.cli.indexacion \
  --indexable "$INDEXABLE" "$tmp/public" \
  || die "no se pudo generar la indexación (robots.txt, sitemap.xml y noindex)"

versionar_por_contenido() {
  local ruta="$1" nombre="$2" nombre_re hash archivo_html
  [ -f "$ruta" ] || return 0
  nombre_re="${nombre//./\\.}"
  hash="$(sha256sum "$ruta" | cut -c1-12)"
  while IFS= read -r -d '' archivo_html; do
    sed -i "s|${nombre_re}?v=${version_estaticos}|${nombre}?v=${hash}|g" "$archivo_html"
  done < <(find "$tmp" -type f -name "*.html" -print0)
}

cfg_medicion="$tmp/public/assets/js/medicion-config.js"
if [ -f "$cfg_medicion" ]; then
  sed -i \
    -e "s/__GA4__/${MADY_GA4:-}/g" \
    -e "s/__GOOGLE_ADS__/${MADY_GOOGLE_ADS:-}/g" \
    -e "s/__CLARITY__/${MADY_CLARITY:-}/g" \
    -e "s/__META_PIXEL__/${MADY_META_PIXEL:-}/g" \
    -e "s/__GTM__/${MADY_GTM:-}/g" \
    "$cfg_medicion" || die "no se pudo configurar la medición en $cfg_medicion"
fi
versionar_por_contenido "$cfg_medicion" "medicion-config.js"

cfg_formulario="$tmp/public/assets/js/formulario-config.js"
if [ -n "${MADY_TURNSTILE_SITEKEY:-}" ] && [ -f "$cfg_formulario" ]; then
  sed -i "s/__TURNSTILE_SITEKEY__/${MADY_TURNSTILE_SITEKEY}/g" "$cfg_formulario" \
    || die "no se pudo configurar Turnstile en $cfg_formulario"
fi
if [ -f "$cfg_formulario" ]; then
  sed -i -e "s/__CTA_ASISTIDO__/${cta_asistido}/g" -e "s/__CTA_FILTRO__/${cta_asistido}/g" "$cfg_formulario" \
    || die "no se pudo configurar el modo del CTA en $cfg_formulario"
  token_chatwoot=""
  if [ "$cta_asistido" = "true" ]; then token_chatwoot="${MADY_CHATWOOT_TOKEN:-}"; fi
  sed -i "s/__CHATWOOT_TOKEN__/${token_chatwoot}/g" "$cfg_formulario" \
    || die "no se pudo configurar el token del widget en $cfg_formulario"
fi
if grep -rlE '__CTA_(ASISTIDO|FILTRO)__' "$tmp/public" >/dev/null 2>&1; then
  die "quedó un comodín del modo del CTA sin reemplazar en el frontend ($(cd "$tmp" && grep -rlE '__CTA_(ASISTIDO|FILTRO)__' public | head -3 | tr '\n' ' '))"
fi
if grep -rlE 'mp-cta' "$tmp/public" >/dev/null 2>&1; then
  die "quedó una mención de mp-cta sin resolver en el frontend ($(cd "$tmp" && grep -rlE 'mp-cta' public | head -3 | tr '\n' ' '))"
fi
versionar_por_contenido "$cfg_formulario" "formulario-config.js"

csp_salida="$tmp/csp-importmap.txt"
rm -f -- "$csp_salida"
PYTHONPATH="$tmp" "$MADY_PYTHON" -m src.infrastructure.cli.csp_importmap "$tmp/public" "$csp_salida" \
  || die "no se pudo calcular el hash CSP del importmap"

# csp-politica.txt: la política CSP de esta versión, con los hashes de sus scripts en línea. Apache la lee por el enlace
# current/ en cada pedido (deploy/vhost-produccion.conf.ejemplo): cambia junto con la página, también con --revertir.
# Va en un solo renglón, sin salto de línea final: no sirve como cabecera de otra forma. Ante cualquier duda sobre el
# contenido se corta acá, antes de activar la versión.
csp_plantilla="$tmp/deploy/csp-report-only.tmpl"
csp_politica="$tmp/csp-politica.txt"
rm -f -- "$csp_politica"
[ -f "$csp_plantilla" ] || die "falta deploy/csp-report-only.tmpl en el paquete"
hashes_csp=""
if [ -f "$csp_salida" ]; then
  hashes_csp="$(cut -f2 "$csp_salida" | sort -u | sed "s/.*/'&'/" | paste -sd' ' -)"
fi
politica="$(sed -n 's/^Header always set Content-Security-Policy-Report-Only "\(.*\)"$/\1/p' "$csp_plantilla")"
politica="${politica/__HASHES_IMPORTMAP__/"$hashes_csp"}"
[[ "$politica" == *"script-src 'self' "* && "$politica" != *__* ]] \
  || die "la plantilla de la CSP no tiene la forma esperada"
# Informes (#50): solo si la ruta está encendida en el .env de la app (CSP_INFORMES_HABILITADO).
case "${MADY_CSP_INFORMES:-false}" in
  true) politica="$politica; report-uri /api/csp-informe" ;;
  false) ;;
  *) die "MADY_CSP_INFORMES debe ser true o false" ;;
esac
LC_ALL=C
[[ "$politica" =~ ^[\ -~]+$ && "$politica" != *[\"\\]* ]] || die "la política CSP tiene caracteres no permitidos"
printf '%s' "$politica" > "$csp_politica" || die "no se pudo escribir $csp_politica"
