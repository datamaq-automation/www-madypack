# Webhook de Chatwoot para el asistente

Chatwoot avisa a MadyPack cuando un operador responde en la bandeja API. El receptor es
`POST /api/asistente/webhook/chatwoot/<token>`.

## El secreto es obligatorio

`CHATWOOT_WEBHOOK_SECRET` es el token de la URL del webhook. Es **obligatorio** si `CHATWOOT_URL`
e `CHATWOOT_INBOX_ID` están puestos:

- Vacío: la ruta **no se monta** (las llamadas dan 404) y el arranque deja un error en el log
  (`asistente chatwoot activo sin CHATWOOT_WEBHOOK_SECRET`). Es cerrado por defecto.
- Token distinto del configurado: 401.
- Generarlo: `openssl rand -hex 32`. Va en `deploy/instalar.env.produccion` o en el `.env` de staging,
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
  `tests/infrastructure/test_logger_token_webhook.py`.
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
       ASISTENTE_WEBSOCKET_HABILITADO=true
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
