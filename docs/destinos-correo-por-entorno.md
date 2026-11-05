# Destinos de correo por entorno

Estado al 05/11/2026. Reemplaza la versión del 27/10, que describía a testing con PHP y a producción como WordPress.
Documento de requisito y de estado. No cambia código ni configuración.

## Requisito

- Cada entorno que envía cotizaciones manda a un destino de correo propio, distinto del de producción.
- Ningún entorno de prueba manda al destino de producción.
- El destino de cada entorno sale de la configuración de ese entorno (`MAIL_DESTINO`), no del código.

## Estado por entorno

| Entorno | Qué corre | `MAIL_DESTINO` | Estado |
|---|---|---|---|
| Producción (`madypack.com.ar`) | backend FastAPI, desde `main` | `contacto@madypack.com.ar` | **Verificado el 05/11/2026** en `/etc/madypack/produccion.env`: correo habilitado, remitente y usuario SMTP `cotizacion@madypack.com.ar`, servidor `vps-5455262-x.dattaweb.com:587` con STARTTLS. Una cotización de prueba por `POST /api/cotizaciones` devolvió `{"ok":true}` (si el SMTP falla, el backend responde `500`) |
| Staging (`staging.madypack.com.ar`) | backend FastAPI, desde `develop` | **a confirmar por DevOps** | El ejemplo del repo (`deploy/staging.env.ejemplo`) trae `MAIL_HABILITADO=false` y `MAIL_DESTINO=contacto@madypack.com.ar`, que es el destino de producción: si alguien habilitara el correo en staging con ese ejemplo, las pruebas llegarían a la casilla real |
| Testing (`testing.madypack.com.ar`) | **a confirmar por DevOps** | a confirmar | El 27/10 se documentó que corría PHP. El PHP es legado y no debe vivir en `main` ni en `develop`; si testing todavía lo ejecuta, hay que retirarlo o reemplazarlo |

## Cómo se configura (backend FastAPI)

- Variable: `MAIL_DESTINO`, junto con `MAIL_HABILITADO`, `MAIL_REMITENTE`, `MAIL_RESPUESTAS` y las `SMTP_*`.
- Se lee en `backend/src/cotizaciones/infrastructure/config.py` (campo `mail_destino` de `Ajustes`) y se pasa a la
  política de envío desde `backend/src/cotizaciones/infrastructure/app.py`.
- El valor real vive en el archivo de entorno de cada servicio, nunca en el repo: `/etc/madypack/produccion.env` en
  producción y `/etc/madypack-staging/staging.env` en staging.
- Probar el SMTP sin cotización de por medio: `probar-correo --destino <casilla>` (envía un mail con datos ficticios, solo
  con `MAIL_HABILITADO=true`).

## Pendiente

- Staging: DevOps confirma el `MAIL_DESTINO` real y que no sea el de producción. Si se habilita el correo en staging,
  asignarle una casilla propia (el nombre lo define el dueño; no se propone acá).
- Testing: confirmar qué corre y, si es PHP, retirarlo.
- Cuando estén definidos, verificar cada entorno con una cotización de prueba que llegue solo a su casilla.
