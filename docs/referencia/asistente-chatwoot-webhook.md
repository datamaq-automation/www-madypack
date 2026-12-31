# Webhook de Chatwoot para el asistente

Hay dos entradas de Chatwoot hacia MadyPack:

- **Bandeja API** (secciones de esta página hasta «Pruebas locales»): Chatwoot avisa cuando un operador
  responde en la bandeja. Receptor: `POST /api/asistente/webhook/chatwoot/<token>`.
- **Agent Bot (MadyBot)**: Chatwoot le manda cada mensaje del visitante al bot y el bot responde. Receptor:
  `POST /api/asistente/agent-bot`, sin token en la URL. Se describe en la sección «Agent Bot (MadyBot)».

## El secreto es obligatorio

`CHATWOOT_WEBHOOK_SECRET` es el token de la URL del webhook. Es **obligatorio** si `CHATWOOT_URL`
e `CHATWOOT_INBOX_ID` están puestos:

- Vacío: la ruta **no se monta** (las llamadas dan 404) y el arranque deja un error en el log
  (`asistente chatwoot activo sin CHATWOOT_WEBHOOK_SECRET`). Es cerrado por defecto.
- Token distinto del configurado: 401.
- Generarlo: `openssl rand -hex 32`. Va en deploy/instalar.env.produccion o en el `.env` de staging,
  nunca en el repo.

## Por qué un token en la URL y no la firma de Chatwoot

Chatwoot 4.20.1 firma los webhooks de las bandejas API con el secreto del canal
(`channel_api.secret`), pero ese secreto no se muestra en la UI ni en la API:

- `app/models/channel/api.rb` incluye `WebhookSecretable` (`has_secure_token :secret`) y
  `db/schema.rb`, tabla `channel_api`, tiene la columna `secret`.
- `app/listeners/webhook_listener.rb` (líneas 122-127) entrega el webhook con
  `secret: inbox.channel.secret`.
- `lib/webhooks/trigger.rb` (líneas 54-60) firma con
  `X-Chatwoot-Signature: sha256=HMAC_SHA256(secret, "<X-Chatwoot-Timestamp>.<cuerpo>")`.
- `app/views/api/v1/models/_inbox.json.jbuilder` (línea 206) solo expone `secret` para SMS
  (`callback_auth_password`). En la UI de la bandeja API aparecen el identificador y el token de
  validación de usuarios, no este secreto.

Como ese secreto no es accesible, usar la firma exigiría leerlo de la base de Chatwoot. Por eso el
receptor compara el token de la URL en tiempo constante (`verificar_token_webhook`).

## Cómo se configura en Chatwoot

1. En la bandeja API (chat.madypack.com.ar), en la configuración del canal, poner **Webhook URL**:

       https://<host de MadyPack>/api/asistente/webhook/chatwoot/<CHATWOOT_WEBHOOK_SECRET>

2. Guardar y responder un mensaje de prueba desde Chatwoot. Debe aparecer en el chat del sitio.
   Un 401 en el log de MadyPack indica un token distinto del configurado.

El token viaja en la URL, así que no debe quedar en capturas ni en el repo.

## Enmascarado en logs

El token va en la ruta, así que puede aparecer en los logs de acceso:

- **uvicorn (app):** `FiltroTokenWebhook` (`src/infrastructure/settings/logger.py`) reemplaza el token
  por `***` en `uvicorn.access` y en los handlers raíz. Los logs propios de la app no incluyen la ruta
  ni el token (`asistente webhook token invalido` no lo menciona). Lo cubren
  `tests/integration/infrastructure/test_logger_token_webhook.py`.
- **Apache (producción y staging):** el `access_log` del vhost registra la ruta completa. **DevOps tiene
  que enmascararla** (un `LogFormat` o una regla que reemplace `/api/asistente/webhook/chatwoot/<token>`)
  antes de activar el chat en producción. Sin eso, el token queda en el log de Apache.

## Rotación del token

Hay que rotarlo si se sospecha que se filtró, o si aparece en un log sin enmascarar.

1. Generar un token nuevo: `openssl rand -hex 32`.
2. Cargarlo en el `.env` del entorno como `CHATWOOT_WEBHOOK_SECRET` (staging o producción) y no en el repo.
3. En la bandeja API de Chatwoot, actualizar la **Webhook URL** a
   `https://<host>/api/asistente/webhook/chatwoot/<token nuevo>`.
4. Reiniciar el servicio de MadyPack para que tome el nuevo valor.
5. Verificar: un mensaje de prueba desde Chatwoot tiene que aparecer en el chat. El token anterior
   tiene que dar 404 (sin token valido la ruta no responde con datos).

Entre el paso 2 y el 4, el webhook viejo responde 401. Conviene hacer los pasos 2 a 4 seguidos.

## Pruebas locales con Chatwoot y ngrok

Para probar el flujo del chat (mensaje del sitio → Chatwoot → respuesta del operador → webhook) sin
tocar staging ni producción. Condiciones:

- **Solo datos de prueba.** Nada de datos reales de clientes en la bandeja de pruebas.
- **El túnel, encendido solo mientras se prueba.** Apagarlo al terminar.
- **El dominio de ngrok no va en el repo** (es público). En este documento aparece como `<dominio-ngrok>`.
- **Token propio**, distinto del de staging y del de producción.

Pasos:

1. En Chatwoot (chat.madypack.com.ar), crear una bandeja **API** llamada «pruebas locales». Anotar su
   *Inbox Identifier* (`<id-bandeja-pruebas>`).
2. Generar un token de pruebas: `openssl rand -hex 32` (`<token-pruebas>`).
3. En el `.env` de la raíz del repo (no versionado):

       ES_WHATSAPP=false
       CHATWOOT_URL=https://chat.madypack.com.ar
       CHATWOOT_INBOX_ID=<id-bandeja-pruebas>
       CHATWOOT_WEBHOOK_SECRET=<token-pruebas>

4. Arrancar el backend: `./run.sh dev`. Escucha en `127.0.0.1:8000` (`--puerto N` cambia el puerto).
   Con `ES_WHATSAPP=false`, `./run.sh dev` regenera la copia del sitio con el chat montado; si se cambia
   `ES_WHATSAPP`, volver a correrlo.
5. Abrir el túnel con el dominio fijo de la cuenta de ngrok:

       ngrok http 8000 --url=<dominio-ngrok>

   ngrok se conecta a `localhost` del equipo, así que llega a `127.0.0.1:8000` aunque el backend no escuche
   en otra interfaz. Esto **no se verificó de punta a punta** al escribir este documento; la primera prueba
   lo confirma (un 200 en `https://<dominio-ngrok>/api/health` antes de configurar Chatwoot).
6. En la bandeja de pruebas, poner la **Webhook URL**:

       https://<dominio-ngrok>/api/asistente/webhook/chatwoot/<token-pruebas>

7. Probar: abrir el chat en `http://127.0.0.1:8000`, escribir, responder desde Chatwoot y ver la respuesta en el
   chat. Un 401 en el log de `./run.sh dev` indica un token distinto del configurado en el paso 3.

Al terminar: cortar ngrok (Ctrl+C), borrar `<token-pruebas>` de la Webhook URL de la bandeja de pruebas y
no reutilizar ese token en staging ni producción.

## Agent Bot (MadyBot)

En Chatwoot 4.20.1, MadyBot es un **Agent Bot**: recibe cada mensaje del visitante por webhook y responde por la
Application API. Receptor: `POST /api/asistente/agent-bot`. La ruta **no lleva token en la URL**: la autenticación es
la firma de Chatwoot.

### Variables

| Variable | Qué es | Dónde está |
|---|---|---|
| `CHATWOOT_AGENT_BOT_SECRET` | *Webhook Secret* del Agent Bot. Firma cada webhook (HMAC-SHA256). | Servidor, cargado desde la base de Chatwoot; no se muestra ni se envía por chat. |
| `CHATWOOT_BOT_TOKEN` | *Access token* del Agent Bot. MadyPack lo usa para responder por la API (`api_access_token`). | Servidor. |
| `CHATWOOT_ACCOUNT_ID` | Id de la cuenta de Chatwoot. Aparece en la URL del panel (`/app/accounts/<id>/...`). | Servidor. |
| `CHATWOOT_URL` | URL de Chatwoot (`https://chat.madypack.com.ar`). | Servidor. |

La ruta **solo se monta si `CHATWOOT_AGENT_BOT_SECRET` tiene valor**. Sin secreto, `POST /api/asistente/agent-bot`
da 404. Con secreto y una firma inválida, da 401. La firma se verifica sobre el cuerpo crudo, con una ventana de
300 segundos contra el encabezado `X-Chatwoot-Timestamp`.

### Cómo se crea el Agent Bot en Chatwoot

1. En Chatwoot, entrar a la configuración de la cuenta y abrir la sección de **Agent Bots**. Crear uno nuevo.
2. Completar:
   - **Name**: el nombre que ve el visitante, por ejemplo `MadyBot`.
   - **Description**: una línea, por ejemplo «Asistente de cotizaciones de Madypack».
   - **Webhook URL** (en Chatwoot, el campo `outgoing_url`):

         https://<host de MadyPack>/api/asistente/agent-bot

3. Guardar. Chatwoot genera el **Access token** (`CHATWOOT_BOT_TOKEN`) y el **Webhook Secret**
   (`CHATWOOT_AGENT_BOT_SECRET`). Cargar los dos en el servidor, junto con `CHATWOOT_ACCOUNT_ID`, sin copiarlos a
   chats, al repo ni a capturas.

### Cómo se asigna a una bandeja

1. En Chatwoot, abrir la **bandeja** (inbox) del sitio, entrar a sus **Configuraciones** y buscar **Bot Configuration**.
2. Elegir el Agent Bot creado. Desde ese momento, los mensajes entrantes de la bandeja van al bot.
3. Para pasar una conversación a un agente humano, el agente la toma en Chatwoot (se la asigna o escribe). MadyBot
   deja de responder en esa conversación (ver «Silencio cuando atiende un agente»).

### Rotación de los dos secretos

Hacer la rotación en un solo paso y reiniciar el servicio. Entre la regeneración en Chatwoot y el reinicio, los
mensajes fallan (401 por firma, o respuestas que no salen).

**Access token (`CHATWOOT_BOT_TOKEN`):**

1. En Chatwoot, en el Agent Bot, regenerar el **Access token** (el equivalente a `reset_access_token` de la API).
2. Cargar el token nuevo en el servidor como `CHATWOOT_BOT_TOKEN`. No se muestra ni se envía por chat.
3. Reiniciar el servicio de MadyPack.
4. Verificar: un mensaje de prueba del sitio tiene que tener respuesta del bot. El token anterior deja de funcionar al
   regenerarlo.

**Webhook Secret (`CHATWOOT_AGENT_BOT_SECRET`):**

1. En Chatwoot, en el Agent Bot, regenerar el **Webhook Secret** (`reset_secret`).
2. Cargar el valor nuevo en el servidor como `CHATWOOT_AGENT_BOT_SECRET`.
3. Reiniciar el servicio.
4. Verificar: un mensaje de prueba tiene que llegar y responderse. Un 401 en el log indica que el secreto del servidor
   no es el que Chatwoot está usando.

Hacer las dos rotaciones por separado, para que una falla no tape a la otra.

### Derivación a WhatsApp de ventas

Cuando el asistente no puede cotizar sola una consulta, deriva a WhatsApp. Reglas:

- **Motivos que derivan** (`ASISTENTE_MOTIVOS_WHATSAPP`): `precio_con_datos`, `fuera_de_catalogo`, `sin_precio`,
  `no_entiende`, `pedido_cliente`. Si el motivo no está en la lista, el bot no deriva por ese motivo.
- **Menos de 1.000 unidades** (motivo `bajo_el_minimo`): van al proveedor tercero, **sin enlace**. Ese motivo no está en
  la lista por defecto, así que no manda enlace de WhatsApp.
- **Enlace**: va al número de ventas de `WHATSAPP_NUMERO` (el mismo de las cotizaciones). Lleva el mensaje precargado,
  la referencia de la conversación (`ref. MadyBot <id>`, sin datos personales), `utm_source=madybot` y
  `utm_content=<motivo>`.
- **Etiqueta**: al derivar, la conversación recibe la etiqueta `derivado_whatsapp`. **La conversación queda abierta.**
- **Después de derivar, el bot sigue atendiendo** (preguntas frecuentes y cotizaciones nuevas). Si el visitante vuelve a
  pedir contacto, el bot repite el mismo enlace sin volver a pedir datos. Si el motor llega a derivada o cierre, la
  próxima consulta arranca una conversación nueva del motor.
- **Evento de medición** (T7): el clic en ese enlace empuja `whatsapp_madybot` al dataLayer con su motivo, solo con
  consentimiento (ver `docs/referencia/medicion-gtm.md`).

### Silencio cuando atiende un agente

Si un agente humano escribe en la conversación (mensaje saliente de un usuario de Chatwoot), MadyBot calla en esa
conversación: pone la etiqueta `atiende_agente` y no responde más a los mensajes del visitante. El silencio es por
conversación. El estado está en la base compartida (ver «Estado compartido entre procesos»).

**Asignada sin escribir:** mientras la conversación tenga una persona asignada (`assignee_type` = `User`) y no esté
pendiente, MadyBot no contesta ni avanza el pedido. Lo mira en el evento y otra vez, en Chatwoot, antes de publicar; si
esa segunda lectura falla o tarda más de 1 s (menos, si pasaron más de 3 s desde
que llegó el mensaje), la respuesta sale. No se guarda: al desasignarla o devolverla a pendiente, vuelve a contestar.
Si la persona ya había escrito, el silencio de arriba sigue.

La asignación automática de la bandeja no se distingue de la de una persona. Chatwoot 4.20.1 solo la hace en
conversaciones abiertas, también las que abrió él porque el bot falló o tardó.

### Mensajes reenviados por Chatwoot
Chatwoot reenvía un evento, con el mismo id, si la respuesta fue 429 o 500: hasta 3 intentos, cada 3 s.
Si no hay respuesta en 5 s (`WEBHOOK_TIMEOUT` de Chatwoot), corta y **no** reenvía: si la conversación estaba pendiente,
la abre para una persona. Leído en Chatwoot 4.20.1: `lib/webhooks/trigger.rb` y `app/jobs/agent_bots/webhook_job.rb`.
- **El mensaje anterior de la conversación sigue en curso:** espera hasta 3 s en total (`ESPERA_TURNO_SEG`) y después
  responde 429. Entre los 3 intentos cubre unos 15 s. El que vuelve puede quedar detrás de otro más nuevo.
  Solo hacen fila los mensajes del visitante: los eventos que el bot ignora se responden enseguida, y el aviso de que
  escribió una persona entra sin esperar.
- **Ya contestado:** se ignora, aunque llegue a otro proceso.
- **En curso en otro proceso:** la ruta responde 429 y Chatwoot lo manda otra vez.
- **No se pudieron leer las etiquetas:** todavía no pasó nada; también responde 429 y el reenvío se atiende.
- **Error propio antes de publicar:** responde 500, el id se suelta y el reenvío se atiende. Si el motor ya había avanzado,
  recibe el mismo texto otra vez.
- **Chatwoot no confirmó la publicación:** el mensaje queda como atendido, porque pudo salir igual. No se reintenta.
- **El proceso se cortó con el mensaje tomado:** el id se libera a los 60 s (`VENCE_SEG`). Los 3 intentos terminan
  antes, en unos 9 s: en ese caso Chatwoot pasa la conversación a una persona. Si el corte fue entre publicar y
  anotarlo, un reenvío posterior puede repetir esa respuesta.

### Reinicio del servicio (estado de la conversación)

El estado del bot por conversación (la sesión del motor, si ya se derivó, si está silenciada) está en la base SQLite
compartida desde T9a, así que sobrevive a los reinicios y lo ven todos los workers. Las etiquetas de la conversación en
Chatwoot (`derivado_whatsapp`, `atiende_agente`) siguen siendo la fuente de respaldo si el estado no está en la base.

Qué hace el servicio cuando llega un mensaje de una conversación sin estado en memoria:

1. Lee las etiquetas de la conversación en Chatwoot (`GET /api/v1/accounts/<id>/conversations/<conv>`, campo `labels`).
2. Arma el estado: `atiende_agente` → el bot calla; `derivado_whatsapp` → el enlace ya se mandó, así que el pedido de
   contacto repite el enlace sin pedir datos otra vez; sin etiquetas → conversación normal.
3. Abre una **sesión nueva del motor sin saludo** (el saludo no se manda). El historial de la conversación queda en
   Chatwoot, no en el motor.
4. Si **no se pueden leer las etiquetas** (Chatwoot caído, error de red), el bot **no contesta ese mensaje** y no
   guarda nada: responde 429, para que Chatwoot lo reenvíe. Se prefiere el silencio a contestar sobre una conversación
   que puede estar atendida por una persona.

Límites conocidos:

- El enlace repetido tras un reinicio lleva `utm_content=desconocido`, porque el motivo de la derivación no está en las
  etiquetas. El enlace y el número de ventas son los mismos.
- Una conversación que se derivó antes del reinicio y pide cotización de nuevo arranca como conversación nueva del motor.

## Estado compartido entre procesos (T9a)

El asistente puede correr con varios workers de uvicorn (por ejemplo, 2 en staging). Para que cualquiera de ellos
atienda cualquier paso de la conversación, el estado de Chatwoot vive en la base SQLite del asistente, no en la
memoria de cada proceso:

- **Dónde vive la base:** `RUTA_BASE_DATOS` (por defecto `datos/madypack.db`). Es la misma base de cotizaciones y del
  asistente; no hace falta otra.
- **Tablas nuevas y aditivas:**
  - `asistente_chatwoot_vinculos`: sesión ↔ conversación de Chatwoot ↔ contacto.
  - `asistente_chatwoot_entrantes`: mensajes de operador pendientes para el widget. Un mensaje se guarda una sola vez
    aunque llegue dos veces (dedupe por el id del mensaje de Chatwoot).
  - `asistente_bot_estados`: estado del Agent Bot por conversación.
  - `asistente_bot_mensajes`: ids de los mensajes que el bot atiende o ya atendió, sin contenido.
  - `asistente_bot_turnos`: quién está atendiendo cada conversación, para que sea un mensaje a la vez.
  - `asistente_contadores`: contadores de las métricas.
- **Cómo llega la respuesta al widget:** el widget la lee por polling de la base, así que funciona aunque el evento
  haya llegado a otro worker. El WebSocket revisa la base cada segundo (`INTERVALO_ENTREGA_WS_SEG`) y entrega lo nuevo;
  el aviso en memoria solo lo despierta antes, si el evento cae en el mismo worker.
- **Ruta y permisos:** `RUTA_BASE_DATOS`. Staging: `/var/lib/madypack-staging/madypack.db`. Producción:
  `/var/lib/madypack/madypack.db`. La base, su `-wal` y su `-shm` quedan en 0600 (la base guarda datos personales).
- **Concurrencia:** la base va en WAL y cada conexión espera hasta 10 s ante bloqueo (`busy_timeout`). Una prueba escribe
  desde dos procesos a la vez y no pierde filas.
- **Retención:** el estado del bot y los ids de los mensajes que atendió vencen a los 7 días. Los ids de la conversación y los
  mensajes pendientes, al plazo de datos (12 meses). Lo borra la purga de `retencion` junto con el resto de la base.
  Una fila sin fecha se borra. El conteo aparece en la salida de `retencion` como «filas del estado de Chatwoot».
- **Qué guarda:** ids de sesión y de conversación, el estado del bot (motor, banderas y motivo, sin texto) y el texto de
  los mensajes del operador que el widget todavía no mostró. Los contadores no tienen datos personales.
- **Token del webhook:** va en la ruta (`/api/asistente/webhook/chatwoot/<token>`). La aplicación enmascara el token en sus
  logs. El access log de Apache, fuera de la aplicación, debe enmascararlo también.
- **Revertir:** `DROP TABLE` de las cinco tablas. No toca las cotizaciones ni las conversaciones del asistente.

## Métricas internas del Agent Bot

`GET /api/asistente/metricas` devuelve contadores que suman todos los workers (viven en la base compartida): eventos
recibidos, respondidos, errores de Chatwoot y eventos ignorados por motivo. No tiene datos personales ni texto de mensajes.

- **Cerrada por defecto:** sin `ASISTENTE_METRICAS_TOKEN` la ruta no se monta (404).
- **Acceso:** cabecera `x-metricas-token` con el valor de `ASISTENTE_METRICAS_TOKEN`. Un token incorrecto responde
  404, para no revelar que la ruta existe. No hay que dejarla públicamente accesible: el token va solo en el servidor.
- **Rotación:** generar un valor nuevo (`openssl rand -hex 32`), cargarlo como `ASISTENTE_METRICAS_TOKEN`, reiniciar.
- **Reinicio:** los contadores se conservan, porque están en la base. El detalle por línea (decisión y motivo) está en el log, con el id de
  conversación de Chatwoot.

### Mensajes atendidos fuera de orden
El bot atiende por orden de llegada. Para saber si hace falta ordenar por orden de envío, se cuentan dos casos:
- **Invertido:** se atendió un mensaje después de otro enviado más tarde. En las métricas es `orden_invertido`, por
  día, dentro de `pasos`; en el registro, `agent bot: orden caso=invertido`.
- **En espera:** el anterior no había terminado y se pidió el reenvío, que puede llegar después de un tercero. Es
  `ignorados_por_motivo.ocupado`.

Cómo leerlo: comparar la suma de `orden_invertido` con `respondidos`. En el registro,
`grep -c 'orden caso=invertido'`. Ninguno lleva texto ni números de conversación o de mensaje.

### Duración de cada turno
Cada mensaje del visitante deja una línea `agent bot: turno …` en el registro del servicio (`medicion_turno.py`):
- `total_ms`: desde que llegó el evento, ya con la firma verificada, hasta la respuesta.
- `espera_ms`: lo que esperó al mensaje anterior de la conversación, en su proceso y en los demás, y el cupo de hilos.
- `chatwoot_ms` y `precios_ms`: lo que tardaron esas llamadas, con su cantidad en `chatwoot_llamadas` y
  `precios_llamadas`. Lo que falta hasta el total es el motor y la base.
- `bien=no`: hubo un error, Chatwoot no confirmó la respuesta o se pidió el reenvío. `motivo` dice cuál.
- `lento=si`: pasó los 5 s en los que Chatwoot corta. Para encontrarlos: `grep 'agent bot: turno.*lento=si'`.

Cada reenvío deja su propia línea. No lleva texto, datos del visitante ni número de conversación.

## Errores técnicos del widget

El widget reporta a `POST /api/asistente/errores` tres tipos de error técnico: `envio_fallido`, `websocket_caido` y
`respuesta_inesperada`. Cada reporte lleva solo el tipo, la versión del JS (la del `?v=` del script) y la marca de tiempo.

- **Sin datos personales:** no lleva texto del chat, ni ids del visitante o de la conversación, ni terceros. El servidor
  acepta solo esos tres campos: cualquier otro responde 422. No depende del consentimiento de marketing.
- **Límite en el cliente:** un mismo tipo se reporta como mucho una vez por minuto, y hay un máximo de 20 por sesión.
- **Límite en el servidor:** 60 reportes por minuto en total; sobre eso responde 429 y no registra nada.
- **Log:** una línea `asistente widget error tipo=<tipo> version=<versión>`.
- **Sin reconexión:** el WebSocket del widget no se reconecta; cuando se cae, pasa a polling. Por eso no hay un tipo
  `websocket_reconectado`.

## Recorrido que califica (apagado)

Con `ASISTENTE_CALIFICA_HABILITADO=true`, el Agent Bot y la bandeja configurados, el chat hace las preguntas del pedido y no pide
datos de contacto ni muestra precio. Da el enlace de WhatsApp (motivo `calificado`) solo si la cantidad llega a
`ASISTENTE_CALIFICA_MINIMO` y la medida es del catálogo (`ASISTENTE_CALIFICA_SOLO_CATALOGO`). No deriva a una persona,
no usa `ASISTENTE_MOTIVOS_WHATSAPP` ni guarda los mensajes que no entiende. Sus textos están pendientes de ventas.
