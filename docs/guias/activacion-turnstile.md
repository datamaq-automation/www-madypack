# Activación de Cloudflare Turnstile (verificación anti-robots)

Estado: el backend (#149, #150) y el instalador (`MADY_TURNSTILE_SITEKEY`) están preparados y son **inertes**: sin
`TURNSTILE_SECRET` y sin clave de sitio no cambia nada. El widget del frontend es #133 (sin mergear). Decisiones del
dueño del 13/11/2026: si Cloudflare no responde se deja pasar el envío y se cuenta aparte; sin JavaScript se acepta con
un tope más bajo; el texto de privacidad se aprueba antes de activar en producción.

## Cómo se comporta según lo que esté configurado

| Servidor | Página | Resultado |
|---|---|---|
| sin `TURNSTILE_SECRET` | sin widget (hoy) | Todo como hoy. No se exige token ni baja el tope por hora. |
| sin `TURNSTILE_SECRET` | con widget | El token se ignora. Todo como hoy. |
| con `TURNSTILE_SECRET` | con widget | Token verificado con Cloudflare; inválido → 422 `verificacion`. |
| con `TURNSTILE_SECRET` | sin widget | **Todo envío sin token queda con el tope de 2 por hora por IP** (no da 422). Ese tope cuenta solo los envíos sin token (un envío con token no lo gasta); el límite normal de 5 sigue contando todos. Es la razón del orden de abajo. |

Por eso el orden es: primero el widget en la página, después el secreto en el servidor.

## Orden de activación

1. **Cloudflare (lo hace el dueño).** Crear el widget de Turnstile en el panel de Cloudflare para `madypack.com.ar`,
   `www.madypack.com.ar` y `staging.madypack.com.ar`. Da una clave pública (`0x…`) y una secreta.
2. **Staging con claves de prueba.** DevOps (con OK del dueño) pone en `instalar.env` de staging
   `MADY_TURNSTILE_SITEKEY=<clave de prueba 1x…>` y en el `.env` del backend `TURNSTILE_SECRET=<secreta de prueba>`.
   Claves de prueba de Cloudflare (según su documentación; confirmarlas ahí): sitio `1x00000000000000000000AA` (siempre
   pasa), `2x00000000000000000000AB` (siempre falla), `3x00000000000000000000FF` (fuerza interacción); secreta
   `1x0000000000000000000000000000000AA` (acepta), `2x0000000000000000000000000000000AA` (rechaza),
   `3x0000000000000000000000000000000AA` (token ya usado). El instalador acepta `0x`, `1x`, `2x` y `3x`.
3. **Probar en staging:** envío con widget (200), con token falso y secreta `2x…` (422 `verificacion`), sin token
   (200, 200 y 429 al tercero; un envío con token antes no gasta ese tope) y con el secreto vacío (todo como antes). Mirar el export: `rechazos_robots`.
4. **Texto de privacidad.** #133 agrega a la política una frase sobre Turnstile. **Debe estar aprobado por el dueño
   antes de activar el widget en producción** (ver el resumen de abajo). #133 no se mergea hasta entonces.
5. **Producción.** Primero merge de #133 y despliegue con `MADY_TURNSTILE_SITEKEY` real (widget visible). Recién
   después `TURNSTILE_SECRET` real en el `.env` y reinicio del servicio. Comprobar con `curl -4` antes y después, y
   que un envío real llegue.
6. **CSP.** Si se activa la CSP (ver `docs/guias/verificacion-ciberdefensa.md` §4), debe permitir
   `https://challenges.cloudflare.com` en `script-src` y `frame-src`.

Reversión: vaciar `TURNSTILE_SECRET` y reiniciar (el backend deja de exigir nada); vaciar `MADY_TURNSTILE_SITEKEY` y
volver a desplegar (el widget desaparece).

## Prueba por loopback (para DevOps, sin datos reales)

Con el backend en el puerto 8001 (el valor real está en `MADY_PUERTO`). Cantidad 1.000: es el mínimo que acepta. El
tiempo `t` es el mínimo cumplido (5000 ms) y `web` queda vacío (honeypot). Con `Accept: application/json` el tiempo es
obligatorio.

```
curl -4 -sS -X POST http://127.0.0.1:8001/api/cotizaciones \
  -H 'Accept: application/json' -H 'Idempotency-Key: prueba-turnstile-0001' \
  -F 'nombre=Prueba Ficticia' -F 'empresa=Empresa de Prueba' -F 'email=prueba@ejemplo.test' \
  -F 'celular=+54 11 5555-0000' -F 'bolsas[0][cantidad]=1000' \
  -F 'bolsas[0][medida]=<una medida de GET /api/medidas>' -F 'bolsas[0][manija]=Con manija' \
  -F 'bolsas[0][papel]=Kraft marrón' -F 'bolsas[0][logo]=Sin logo' \
  -F 'novedades=No' -F 'web=' -F 't=5000' -F 'cf-turnstile-response=XXXX.DUMMY.TOKEN.XXXX'
```

- La medida debe ser una de las que devuelve `GET /api/medidas`.
- Respuesta esperada con el secreto de prueba `1x…`: `200 {"ok": true, ...}`. Con `2x…`: `422` con
  `errores: ["verificacion"]`. Sin el campo `cf-turnstile-response` y con secreto: `200`, pero el tercer envío de la
  hora da `429`.
- **Mail real:** si `MAIL_HABILITADO=true` sale el mail a MadyPack y la confirmación a `prueba@ejemplo.test`. Para que
  no salga ninguno hay que arrancar el backend con `MAIL_HABILITADO=false`, que es un cambio de configuración del
  servidor (OK del dueño); en ese caso la cotización queda guardada con el mail "pendiente" y la respuesta es `200`.
  Lo más limpio es probar en staging.
- **Queda un registro** de la prueba en la base (y, en producción, suma al export y a la medición del día). No hay forma
  de probar un envío válido sin que se guarde; por eso se prueba en staging y no en producción.
- `GET /api/medidas` y `GET /api/health` no escriben nada y sirven para comprobar que el servicio está arriba.

## Resumen del texto de privacidad que agrega #133 (en lenguaje simple)

Es **una sola frase**, agregada a la lista de cookies "Necesarias" de `politica-de-privacidad.html`:

> "Al enviar el formulario, una verificación de Cloudflare (Turnstile) comprueba que quien lo envía es una persona y no
> un robot; para eso analiza datos técnicos del navegador."

Qué dice y qué no:

- **Dice:** que Cloudflare comprueba que sos una persona, que lo hace al enviar el formulario y que analiza datos
  técnicos del navegador. Lo ubica entre las "necesarias", junto a la frase existente de que no se usan para seguirte ni
  para publicidad.
- **No dice:** que nuestro servidor le manda a Cloudflare el código de verificación (token) **y la dirección IP** de
  quien envía; que Cloudflare es un tercero (con servidores fuera de la Argentina); ni cuánto tiempo guarda eso.
- **Cookies según Cloudflare:** el uso normal del widget entrega un token y, según su documentación, **no necesita
  cookies**; solo si se activa la opción "pre-clearance" emite la cookie `cf_clearance`, que no usamos. Cloudflare dice
  que las cookies de sus servicios son "estrictamente necesarias". Aun así, el texto ya menciona una "cookie técnica de
  seguridad" del servicio que protege el sitio. Fuentes: la documentación de Cloudflare sobre
  [cookies](https://developers.cloudflare.com/fundamentals/reference/policies-compliances/cloudflare-cookies/) y
  [pre-clearance](https://developers.cloudflare.com/turnstile/reference/pre-clearance-support). No verificado contra la
  página de privacidad de Turnstile.
- **Para decidir el dueño:** si alcanza con esa frase o si conviene agregar que se envían el token y la IP a Cloudflare
  y que Cloudflare es un tercero. La redacción final y su alcance legal son del dueño.
