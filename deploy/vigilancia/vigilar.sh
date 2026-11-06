#!/usr/bin/env bash
# Vigilancia externa de madypack.com.ar. Corre en OTRO servidor (vps-datamaq), no en producción: un aviso
# no puede depender de lo que vigila. Avisa por Telegram. Los mensajes nunca llevan datos de clientes.
#
# Uso: madypack-vigilar sitio      portada y API responden (cada 5 min; avisa al 2.º fallo seguido y al volver)
#      madypack-vigilar copias     la última copia cifrada descargada es reciente (una vez por día)
#      madypack-vigilar probar     manda un mensaje de prueba (comprueba token y chat)
#      madypack-vigilar descubrir  muestra el chat_id de quien le escribió al bot (solo hace falta el token)
#
# Configuración por variables de entorno (las carga systemd desde /etc/madypack-vigilancia/vigilancia.env,
# que tiene el token y NO se versiona; ver vigilancia.env.ejemplo). El token viaja a curl por un archivo de
# configuración anónimo, no por argumentos: no aparece en `ps` ni en los logs.
set -euo pipefail

SITIO_URL="${SITIO_URL:-https://madypack.com.ar/}"
API_URL="${API_URL:-https://madypack.com.ar/api/medidas}"
CARPETA_COPIAS="${CARPETA_COPIAS:-/var/lib/madypack-copias}"
ESTADO_DIR="${ESTADO_DIR:-/var/lib/madypack-vigilancia}"
MAX_HORAS_COPIA="${MAX_HORAS_COPIA:-26}"
FALLOS_PARA_AVISAR="${FALLOS_PARA_AVISAR:-2}"

telegram() { # $1 = método de la API; el resto, argumentos de curl
  local metodo="$1"
  shift
  curl -sS -f -m 15 --config <(printf 'url = "https://api.telegram.org/bot%s/%s"\n' "$TELEGRAM_TOKEN" "$metodo") "$@"
}

enviar() { # $1 = texto
  telegram sendMessage --data-urlencode "chat_id=$TELEGRAM_CHAT_ID" --data-urlencode "text=$1" -o /dev/null
}

sondear() { # $1 = URL. Éxito solo con HTTP 200 (reintenta 2 veces ante errores transitorios).
  local codigo
  codigo=$(curl -sS -o /dev/null -m 10 --retry 2 --retry-delay 3 -w '%{http_code}' "$1" 2>/dev/null) || codigo=000
  [ "$codigo" = "200" ]
}

modo_sitio() {
  local caidos=() fallos=0 archivo="$ESTADO_DIR/sitio.fallos"
  sondear "$SITIO_URL" || caidos+=("portada")
  sondear "$API_URL" || caidos+=("API")
  mkdir -p "$ESTADO_DIR"
  if [ -f "$archivo" ]; then fallos=$(<"$archivo"); fi
  case "$fallos" in '' | *[!0-9]*) fallos=0 ;; esac
  if [ "${#caidos[@]}" -gt 0 ]; then
    fallos=$((fallos + 1))
    # Si el envío falla no se guarda el contador: el próximo chequeo vuelve a intentar el aviso.
    if [ "$fallos" -eq "$FALLOS_PARA_AVISAR" ]; then
      enviar "⚠️ madypack.com.ar no responde (${caidos[*]}). Se confirmó en $FALLOS_PARA_AVISAR chequeos seguidos."
    fi
    echo "$fallos" >"$archivo"
  else
    if [ "$fallos" -ge "$FALLOS_PARA_AVISAR" ]; then
      enviar "✅ madypack.com.ar volvió a responder."
    fi
    echo 0 >"$archivo"
  fi
}

modo_copias() {
  local ultima marca epoch horas
  ultima=$(find "$CARPETA_COPIAS" -maxdepth 1 -type f -name 'madypack-*.db.age' -printf '%f\n' 2>/dev/null |
    grep -E '^madypack-[0-9]{8}-[0-9]{6}(-[0-9]+)?\.db\.age$' | sort | tail -n 1 || true)
  if [ -z "$ultima" ]; then
    enviar "⚠️ Respaldo: no hay copias cifradas descargadas en el servidor de vigilancia."
    return
  fi
  marca=${ultima#madypack-} # AAAAMMDD-HHMMSS..., hora UTC del servidor de producción
  epoch=$(date -u -d "${marca:0:4}-${marca:4:2}-${marca:6:2} ${marca:9:2}:${marca:11:2}:${marca:13:2}" +%s)
  horas=$((($(date -u +%s) - epoch) / 3600))
  if [ "$horas" -gt "$MAX_HORAS_COPIA" ]; then
    enviar "⚠️ Respaldo atrasado: la última copia cifrada es de hace $horas h (límite $MAX_HORAS_COPIA h)."
  fi
}

modo_descubrir() { # Imprime los chat_id de los mensajes que recibió el bot. No imprime el token.
  local respuesta ids
  respuesta=$(telegram getUpdates) || {
    echo "Telegram rechazó el token o no respondió: revisá que el token esté completo y sea el del bot." >&2
    return 1
  }
  ids=$(grep -oE '"chat":\{"id":-?[0-9]+' <<<"$respuesta" | grep -oE -- '-?[0-9]+$' | sort -u || true)
  if [ -z "$ids" ]; then
    echo "El bot no recibió mensajes: escribile \"hola\" desde Telegram y repetí." >&2
    return 1
  fi
  echo "$ids"
}

if [ -z "${TELEGRAM_TOKEN:-}" ]; then
  echo "Falta TELEGRAM_TOKEN en el entorno." >&2
  exit 2
fi
case "${1:-}" in
sitio | copias | probar)
  if [ -z "${TELEGRAM_CHAT_ID:-}" ]; then
    echo "Falta TELEGRAM_CHAT_ID en el entorno (se obtiene con: madypack-vigilar descubrir)." >&2
    exit 2
  fi
  ;;
esac
case "${1:-}" in
sitio) modo_sitio ;;
copias) modo_copias ;;
probar) enviar "✅ Prueba de aviso de Madypack: Telegram está bien configurado." ;;
descubrir) modo_descubrir ;;
*)
  echo "Uso: $0 sitio|copias|probar|descubrir" >&2
  exit 2
  ;;
esac
