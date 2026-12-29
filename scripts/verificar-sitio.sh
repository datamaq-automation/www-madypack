#!/usr/bin/env bash
# Verifica un sitio de MadyPack (staging, ensayo o producción) con pedidos GET de solo lectura.
# No envía formularios ni modifica nada. Sale con 0 si todo coincide y con 1 si algo falla.
#
# Uso: scripts/verificar-sitio.sh <url-base> [opciones]
#   --produccion        espera un sitio indexable: sin noindex, robots con Allow y Sitemap,
#                       sitemap.xml en 200, y que www redirija (301) al dominio sin www.
#                       Sin esta opción se espera un entorno de pruebas.
#                       Desde afuera /api/health da 403 (es solo local por decisión del dueño).
#   --linea-base        control previo a un despliegue: una CSP que no permite los scripts de la portada se
#                       informa y no cuenta como falla, para no frenar la versión que la corrige.
#   --csp-obligatoria   exige que la portada mande Content-Security-Policy. Para usar cuando se active.
#   --resolver H:P:IP   como curl --resolve. Ensayo en el servidor:
#                       --resolver prueba-corte.madypack.com.ar:443:127.0.0.1
#                       (con --resolver no se comprueba www, salvo que se pase también el de www.<dominio>)
#   --inseguro          curl -k (el certificado del ensayo no coincide con el nombre)
#   --commit <sha>      exige que /api/health informe ese commit (o que empiece con ese prefijo).
#                       /api/health solo se lee en staging o desde el propio servidor: con --commit
#                       se espera 200 también en producción.
#
# Las redirecciones salen de backend/src/cotizaciones/domain/redirecciones.py y de
# deploy/redirecciones-apache.conf.ejemplo. Si cambian allá, se cambian acá.
set -euo pipefail

# shellcheck source=scripts/lib/coherencia-cta.sh
# shellcheck source=scripts/lib/coherencia-cta.sh disable=SC1091
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/coherencia-cta.sh"
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

BASE=""
MODO="pruebas"
COMMIT=""
LINEA_BASE=0
EXIGE_CSP=0
RESOLVERS=""
# --connect-timeout y --retry: una conexión que tarda en abrirse (1 a 5 s es normal en algunas redes) o se pierde no debe
# contarse como falla del sitio. Los reintentos solo cubren errores transitorios de red y 5xx 408/429/500/502/503/504.
CURL=(curl -4 -s -m 20 --connect-timeout 5 --retry 2 --retry-delay 1)

while [ $# -gt 0 ]; do
  case "$1" in
    --produccion) MODO="produccion" ;;
    --linea-base) LINEA_BASE=1 ;;
    --csp-obligatoria) EXIGE_CSP=1 ;;
    --resolver) CURL+=(--resolve "${2:?falta el valor de --resolver}"); RESOLVERS+=" $2"; shift ;;
    --inseguro) CURL+=(-k) ;;
    --commit) COMMIT="${2:?falta el valor de --commit}"; shift ;;
    -*) echo "opción desconocida: $1" >&2; exit 2 ;;
    *) BASE="${1%/}" ;;
  esac
  shift
done
[ -n "$BASE" ] || { echo "uso: $0 <url-base> [--produccion] [--linea-base] [--csp-obligatoria] [--resolver H:P:IP] [--inseguro] [--commit sha]" >&2; exit 2; }

OK=0
FALLAS=0
ok() { printf '  ok     %s\n' "$1"; OK=$((OK + 1)); }
falla() { printf '  FALLA  %s\n' "$1"; FALLAS=$((FALLAS + 1)); }

# comprobar <url completa> <código> <destino completo o ""> <etiqueta>: compara el código y, si se pasa destino, a dónde redirige.
comprobar() {
  local url="$1" cod="$2" dest="$3" etiqueta="$4" salida c r
  salida="$("${CURL[@]}" -o /dev/null -w '%{http_code}|%{redirect_url}' "$url" || true)"
  c="${salida%%|*}"
  r="${salida#*|}"
  if [ -n "$dest" ]; then
    if [ "$c" = "$cod" ] && [ "$r" = "$dest" ]; then ok "$etiqueta -> $cod $dest"; else falla "$etiqueta: se esperaba $cod $dest y dio ${c:-sin respuesta} ${r:-}"; fi
  else
    if [ "$c" = "$cod" ]; then ok "$etiqueta -> $cod"; else falla "$etiqueta: se esperaba $cod y dio ${c:-sin respuesta}"; fi
  fi
}

# esperar <ruta> <código> [destino]: lo mismo sobre la URL base. El destino es una ruta de este mismo sitio.
esperar() {
  comprobar "$BASE$1" "$2" "${3:+$BASE$3}" "$1"
}

# hashes_en_linea: hash CSP de cada script en línea de $portada, uno por renglón. Lo calcula el mismo código que el instalador.
hashes_en_linea() {
  local carpeta estado=0
  carpeta="$(mktemp -d)"
  printf '%s' "$portada" >"$carpeta/index.html"
  python3 -I "$RAIZ/src/infrastructure/cli/csp_importmap.py" "$carpeta" "$carpeta/hashes" 2>/dev/null || estado=1
  if [ -f "$carpeta/hashes" ]; then cut -f2 "$carpeta/hashes"; fi
  rm -rf "$carpeta"
  return "$estado"
}

# fuentes_de_scripts <política>: la directiva que decide sobre los scripts en línea, o nada si no hay ninguna.
fuentes_de_scripts() {
  local nombre directiva
  for nombre in script-src-elem script-src default-src; do
    directiva="$(tr ';' '\n' <<<"$1" | sed 's/^[[:space:]]*//' | grep -iE "^$nombre([[:space:]]|\$)" | head -n 1 || true)"
    if [ -n "$directiva" ]; then printf '%s\n' "$directiva"; return 0; fi
  done
}

# politicas_por_renglon: una cabecera puede traer varias políticas separadas por coma y el navegador aplica todas.
politicas_por_renglon() {
  local linea politica
  while IFS= read -r linea; do
    while IFS= read -r politica; do
      if [[ "$politica" =~ [^[:space:]] ]]; then printf '%s:%s\n' "${linea%%:*}" "$politica"; fi
    done < <(tr ',' '\n' <<<"${linea#*:}")
  done
}

# sin_hashes <política>: la política sin sus hashes, para compararla con la plantilla del repo.
sin_hashes() { sed -E "s/ '(sha256-[^']*)'//g; s/^ +//; s/ +\$//" <<<"$1"; }

# comprobar_csp: los scripts en línea de $portada (el import map cambia en cada release) tienen que estar en la CSP de
# $cabeceras. Si es de solo informe no bloquea nada: se informa y no cuenta como falla. Si es obligatoria, es una falla,
# salvo con --linea-base: antes de desplegar solo se informa. Una portada sin scripts en línea falla siempre.
comprobar_csp() {
  local politicas linea nombre politica fuentes hash hashes faltan plantilla calculado=si
  plantilla="$(sed -n 's/^Header always set [^ ]* "\(.*\)"$/\1/p' "$RAIZ/deploy/csp-report-only.tmpl")"
  plantilla="${plantilla/ __HASHES_IMPORTMAP__/}"
  politicas="$(tr -d '\r' <<<"$cabeceras" | grep -iE '^content-security-policy(-report-only)?:' || true)"
  if [ "$EXIGE_CSP" -eq 1 ] && ! grep -qiE '^content-security-policy:.*[^[:space:]]' <<<"$politicas"; then
    falla "la portada no manda Content-Security-Policy, o la manda vacía"
  fi
  if [ -z "$politicas" ]; then printf '  info   la portada no manda CSP: no se compara\n'; return 0; fi
  hashes="$(hashes_en_linea)" || calculado=no
  # La portada siempre tiene scripts en línea: sin ninguno, llegó vacía o cortada, y no hay nada comprobado.
  [ -n "$hashes" ] || calculado=no
  while IFS= read -r linea; do
    nombre="$(tr '[:upper:]' '[:lower:]' <<<"${linea%%:*}")"
    politica="${linea#*:}"
    fuentes="$(fuentes_de_scripts "$politica")"
    faltan=""
    if [ "$calculado" = no ]; then
      faltan=" (no se pudieron calcular los hashes de la portada)"
    elif [ -n "$fuentes" ] && ! { grep -qi "'unsafe-inline'" <<<"$fuentes" && ! grep -qiE "'(sha(256|384|512)|nonce)-" <<<"$fuentes"; }; then
      for hash in $hashes; do
        if ! grep -qF "'$hash'" <<<"$fuentes"; then faltan+=" $hash"; fi
      done
    fi
    if [ "$(sin_hashes "$politica")" != "$plantilla" ]; then
      printf '  info   %s no es la de deploy/csp-report-only.tmpl de este commit\n' "$nombre"
    fi
    if [ -z "$faltan" ]; then
      ok "$nombre permite los scripts en línea de la portada"
    elif [ "$nombre" = content-security-policy ] && [ "$LINEA_BASE" -eq 1 ] && [ "$calculado" = si ]; then
      printf '  info   %s bloquea scripts en línea de la portada; es la línea base y no frena el despliegue:%s\n' "$nombre" "$faltan"
    elif [ "$nombre" = content-security-policy ]; then
      falla "$nombre no permite scripts en línea de la portada y el navegador los bloquea:$faltan"
    else
      printf '  info   %s no incluye scripts en línea de la portada; es de solo informe y no bloquea:%s\n' "$nombre" "$faltan"
    fi
  done < <(politicas_por_renglon <<<"$politicas")
}

echo "== $BASE (modo: $MODO)"

echo "-- rutas del front y de la API (200)"
for ruta in / /index.html /politica-de-privacidad.html /robots.txt /site.webmanifest /favicon.ico; do
  esperar "$ruta" 200
done
# /api/health es solo local en producción (decisión del dueño): desde afuera da 403.
if [ "$MODO" = "produccion" ] && [ -z "$COMMIT" ]; then esperar /api/health 403; else esperar /api/health 200; fi

echo "-- rutas viejas de WordPress que ya no existen (410)"
for ruta in /gracias/ /agradecimiento/ /terminos-y-condiciones/ /checkout/ /mi-cuenta/ /prize123 /wp-json/x /feed/ /site/otra/; do
  esperar "$ruta" 410
done
echo "-- PHP: el sitio nuevo no sirve ninguno, todo .php da 410 (no 503)"
for ruta in /enviar.php /xmlrpc.php; do
  esperar "$ruta" 410
done

echo "-- rutas viejas con equivalente en el sitio nuevo (301)"
esperar /quienes-somos/ 301 /
esperar /site/quienes-somos/ 301 /
esperar /nosotros/ 301 /
esperar /contacto/ 301 /#contacto
esperar /cotizacion/ 301 /#cotizar
esperar /politica-de-privacidad/ 301 /politica-de-privacidad.html
esperar /productos/ 301 /#catalogo
esperar /productos/1833/ 301 /#catalogo
esperar /product-category/bolsas-papel/ 301 /#catalogo
esperar /tienda/ 301 /#catalogo
# Destino pendiente de decisión del dueño (/#cotizar o /#catalogo): se informa, no se exige.
info="$("${CURL[@]}" -o /dev/null -w '%{http_code} %{redirect_url}' "$BASE/productos/servicio-de-confeccion-de-bolsas-de-papel/" || true)"
printf '  info   /productos/servicio-de-confeccion-de-bolsas-de-papel/ -> %s (destino pendiente de decisión)\n' "$info"

# Los anuncios de Google traen ?gclid=... y ?utm_*: tienen que llegar antes del ancla (#), no pegados detrás.
echo "-- la consulta de los anuncios (gclid, utm_*) se conserva, antes del ancla"
esperar "/contacto/?gclid=ABC123&utm_source=google" 301 "/?gclid=ABC123&utm_source=google#contacto"
esperar "/cotizacion/?gclid=ABC123" 301 "/?gclid=ABC123#cotizar"
esperar "/productos/?gclid=ABC123" 301 "/?gclid=ABC123#catalogo"

# www tiene que redirigir (301) al dominio sin www, conservando ruta y consulta.
if [ "$MODO" = "produccion" ]; then
  echo "-- www redirige al dominio sin www"
  host="${BASE#*://}"
  host="${host%%/*}"
  if [ -n "$RESOLVERS" ] && [[ "$RESOLVERS" != *"www.$host"* ]]; then
    printf '  info   con --resolver no se comprueba www (falta --resolver para www.%s)\n' "$host"
  elif [[ "$host" == www.* ]]; then
    printf '  info   la URL base ya es www: no se comprueba www\n'
  else
    comprobar "${BASE%%://*}://www.$host/politica-de-privacidad.html?x=1" 301 "$BASE/politica-de-privacidad.html?x=1" "www.$host/politica-de-privacidad.html?x=1"
  fi
fi

echo "-- contenido"
portada="$("${CURL[@]}" "$BASE/" || true)"
if grep -q 'action="/api/cotizaciones"' <<<"$portada"; then ok "la portada envía el formulario a /api/cotizaciones"; else falla "la portada no tiene action=\"/api/cotizaciones\" (¿front viejo?)"; fi
# En producción, desde afuera, /api/health da 403: ni el estado ni el commit se pueden leer.
if [ "$MODO" != "produccion" ] || [ -n "$COMMIT" ]; then
  salud="$("${CURL[@]}" "$BASE/api/health" || true)"
  if grep -q '"estado":"ok"' <<<"$salud"; then ok "/api/health informa estado ok"; else falla "/api/health no informa estado ok: ${salud:-sin respuesta}"; fi
  version="$(sed -n 's/.*"commit":"\([0-9a-f]*\)".*/\1/p' <<<"$salud")"
  printf '  info   commit en servicio: %s\n' "${version:-desconocido}"
  if [ -n "$COMMIT" ]; then
    if [[ -n "$version" && "$version" == "$COMMIT"* ]]; then ok "el commit en servicio es el esperado"; else falla "el commit en servicio (${version:-desconocido}) no es $COMMIT"; fi
  fi
fi

echo "-- modo del CTA publicado (el backend ya no tiene una ruta pública para compararlo)"
config_cta="$("${CURL[@]}" "$BASE/assets/js/formulario-config.js" || true)"
IFS=$'\t' read -r tipo_cta mensaje_cta <<<"$(coherencia_cta "$config_cta")"
case "$tipo_cta" in
  ok) ok "$mensaje_cta" ;;
  info) printf '  info   %s\n' "$mensaje_cta" ;;
  *) falla "$mensaje_cta" ;;
esac

echo "-- indexación"
cabeceras="$("${CURL[@]}" -I "$BASE/" || true)"
politica="$("${CURL[@]}" "$BASE/politica-de-privacidad.html" || true)"
if [ "$MODO" = "produccion" ]; then
  if grep -qi '^x-robots-tag:.*noindex' <<<"$cabeceras"; then falla "la portada manda X-Robots-Tag: noindex"; else ok "la portada no manda noindex"; fi
  if grep -qi 'noindex' <<<"$politica"; then falla "politica-de-privacidad.html todavía tiene noindex"; else ok "politica-de-privacidad.html sin noindex"; fi
  robots="$("${CURL[@]}" "$BASE/robots.txt" || true)"
  if grep -q '^Allow: /' <<<"$robots" && grep -q '^Sitemap: ' <<<"$robots"; then ok "robots.txt con Allow y Sitemap"; else falla "robots.txt sin Allow o sin Sitemap"; fi
  esperar /sitemap.xml 200
else
  if grep -qi '^x-robots-tag:.*noindex' <<<"$cabeceras"; then ok "el entorno de pruebas manda noindex"; else falla "el entorno de pruebas NO manda noindex (¿se publicó como producción?)"; fi
fi

echo "-- CSP y scripts en línea"
comprobar_csp

echo
echo "== $OK correctas, $FALLAS con falla"
[ "$FALLAS" -eq 0 ]
# SPDX-License-Identifier: AGPL-3.0-or-later
