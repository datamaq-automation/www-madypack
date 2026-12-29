# Aviso mínimo de fallas por Telegram

Tarea programada, aparte de la app web, que manda un mensaje **solo si algo falla**. No es un reporte diario, no usa
base de datos y no manda datos de visitantes ni IP. Código: `src/*/avisos/` y `src/infrastructure/cli/avisar_fallas.py`.

## Qué mira, cada 15 minutos

| Chequeo | Origen | Es falla si |
|---|---|---|
| Respaldo de Madypack | `/var/lib/madypack-exportes/ultimo-respaldo.json` | más de 26 h |
| MySQL, chat (base y adjuntos), contraseñas | fecha del `.age` más nuevo en `/var/lib/respaldo-externo/` | más de 26 h, o vacío |
| Copia externa (R2) | `/var/lib/respaldo-r2/estado.json` | `estado` distinto de `ok`, o `fin` de más de 26 h |
| Acceso al servidor | `/var/lib/ssh-acceso-chequeo/estado.json` | `estado` es `alerta`, o más de 2 h sin actualizarse |
| Certificados | `/var/lib/cert-origen/estado.json` | menos de 14 días (30 si `renovacion` es `manual`), o más de 36 h sin actualizarse, o falta un dominio de `AVISO_DOMINIOS` |
| Borrado de datos vencidos | `systemctl show` de `madypack-retencion` (servicio y timer), solo lectura | dos corridas seguidas con el timer apagado, la última corrida mal, el dato ilegible o demasiado tiempo sin correr: 26 h, o 32 días si está en `--simular` |
| Servicios y portadas | GET a los tres servicios locales, a las dos portadas y al chat | dos corridas seguidas sin un 200 |

Un estado que falta, no se puede leer o tiene otro formato **es una falla**. El acceso SSH usa el criterio del chequeo
existente: un ingreso normal no se avisa. Con una alerta abierta, avisa de nuevo si aparece otra o entra otro ingreso
desconocido; no avisa si una vence.

**Borrado de datos vencidos.** El plazo sale del modo de la unidad: al pasar de la simulación mensual al borrado diario, o al
volver, cambia solo. Después de un reinicio usa el último disparo del timer, que systemd conserva si el timer es
`Persistent=true`. Donde no están ni el servicio ni el timer (staging, una PC) no hay nada que vigilar y no avisa;
`--simular` lo muestra con `⚪`. Por eso, si alguien desinstala las dos unidades, tampoco avisa. El resultado de la última
corrida se pierde al reiniciar: una falla ya avisada figura como normalizada hasta la corrida siguiente.

## Cuándo manda

Al empezar una falla, si cambia, cada 24 h mientras siga y cuando se normaliza. Si Telegram falla, no la da por avisada
y la corrida siguiente lo repite. Lo ya avisado queda en `/var/lib/madypack-aviso/marcas.json`; borrarlo repite los avisos.

Al terminar hace un GET a healthchecks.io. Si el aviso deja de correr o no puede enviar, falta ese latido y avisa
healthchecks.io. Configurarlo con período de 15 minutos y gracia de 30.

## Ingreso con la llave del dueño

Si entre los ingresos de los últimos 7 días hay una conexión con `categoria` `dueno_ip_nueva` que todavía no avisó, manda
un mensaje suelto con la cantidad de conexiones nuevas. No es una falla: no se recuerda ni avisa que se normalizó. Mira
los 7 días (`ingresos_7d`) y no solo la ventana de 90 minutos, para no perder un ingreso si el aviso estuvo caído. La
primera corrida, sin memoria previa, manda un solo mensaje con todas las conexiones nuevas de los últimos 7 días: es
esperable y no significa que alguien esté entrando en ese momento.

En `marcas.json` guarda solo los momentos de los ingresos ya vistos, sin la IP. Con la versión 2 del chequeo, que no
tiene esa categoría, no hace nada.

## Modos

- `--simular`: muestra cómo está cada chequeo. No envía, no guarda y no pide secretos.
- `--probar`: manda un único mensaje de prueba. No revisa nada.

Como root, con los mismos permisos que la unidad (`--probar` necesita también `telegram.env`):

```bash
systemd-run --pipe --wait -p User=mady-hub -p Group=mady-hub \
  -p SupplementaryGroups="madypack-exportes respaldo-externo" \
  -p WorkingDirectory=/opt/apache/madypack/current -p EnvironmentFile=/etc/madypack/aviso.env \
  /opt/apache/madypack/venv/bin/python -m src.infrastructure.cli.avisar_fallas --simular

systemd-run --pipe --wait -p User=mady-hub -p Group=mady-hub \
  -p WorkingDirectory=/opt/apache/madypack/current -p EnvironmentFile=/etc/mady-hub/telegram.env \
  /opt/apache/madypack/venv/bin/python -m src.infrastructure.cli.avisar_fallas --probar
```

- `--simular` imprime una línea `✅ <chequeo>: bien` por chequeo, o `🔴 <chequeo>: <detalle>.` y debajo `Qué hacer: …`,
  o `⚪ <chequeo>: no está instalada en este equipo`.
  Sale con 0 aunque haya fallas.
- `--probar` imprime `mensaje de prueba enviado`.
- Salida: 0 terminó, 1 no pudo avisar, 2 falta configuración.

## Qué necesita en el servidor

Las unidades son `deploy/madypack-aviso.service.ejemplo` y `deploy/madypack-aviso.timer.ejemplo`; se instalan sin el
sufijo `.ejemplo`.

- **Cuenta `mady-hub`**, sin root. La unidad suma los grupos `madypack-exportes` y `respaldo-externo`.
- **ACL de lectura** para `mady-hub` en `/var/lib/ssh-acceso-chequeo/`: hoy no puede leerla. `estado.json` se reemplaza en
  cada corrida, así que hace falta también la ACL por defecto de la carpeta. Lleva el OK del dueño.
- **`/etc/mady-hub/telegram.env`** (ya existe): `TELEGRAM_TOKEN` y `TELEGRAM_CHAT_ID`.
- **`/etc/madypack/aviso.env`** (nuevo, root 600): `AVISO_PING_URL` y `AVISO_DOMINIOS`. Lo carga el dueño.
  `AVISO_DOMINIOS` son los dominios que tienen que figurar en `cert-origen/estado.json`, separados por comas y escritos
  igual que ahí. Si falta la variable, el comando sale con error. `--simular` la usa solo si está cargada.
- **Un release de `www-madypack` que incluya este código.** Volver a uno anterior lo deja sin correr.

Los dos archivos los lee systemd con `EnvironmentFile`; el programa no los abre. Más adelante conviene un archivo propio
con solo el token y el chat: `telegram.env` es del parte diario y también lo usa la alerta de disco.

Rollback: `systemctl disable --now madypack-aviso.timer` y pausar el monitor de healthchecks.io.

## Sin verificar en el servidor

- La forma de cada ingreso del chequeo SSH v3 (`ts`, `ip`, `categoria`): sale de lo que informó DevOps. Si no coincide,
  avisa «el dato no se entiende». Correr `--simular` como `mady-hub` antes de activar el timer. Solo lo comprueba si en
  `ingresos_7d` ya hay algún ingreso `dueno_ip_nueva`; si no hay ninguno, queda sin comprobar.
- Qué variables tiene `telegram.env`: es de root y nadie lo abrió. El aviso usa dos; la unidad quita las `MYSQL_*` que
  nombra la documentación del parte diario, por si están.
- El formato de `cert-origen/estado.json` (sale de la documentación de `parte-diario`) y el de `fin` en el estado de R2:
  tiene que traer zona horaria. Si no coinciden, avisa «el dato no se entiende».
- Que la cuenta `mady-hub` pueda leer `systemctl show` desde la unidad. Es una consulta sin privilegios; si no puede, avisa
  «no se sabe cómo está» sin afectar a los demás chequeos.
- Que las dos portadas públicas den 200 desde el propio servidor.
