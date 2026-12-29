# Tareas programadas (export diario y reenvío de mails)

Volver a [Despliegue a staging y a producción](LEEME.md).

## Export diario de cotizaciones (vps-mady)

Un archivo JSON por día con el conteo agregado de cotizaciones (fecha, total y cantidad por estado del mail), sin datos personales. Lo escribe `madypack-export-cotizaciones.timer` **todos los días a las 06:00, hora de Argentina**, y el archivo que queda es el del **día anterior**. El contrato para quien lo consume (mady-hub) está en `docs/referencia/export-cotizaciones.md`.

- **Carpeta de salida:** `/var/lib/madypack-exportes` (`EXPORT_COTIZACIONES_RUTA`). La crea DevOps antes de instalar el timer, con dueño `madypack`, grupo `madypack-exportes` y modo `2750` (setgid: los archivos heredan el grupo). Fuera de los releases.
- **Archivo:** `AAAA-MM-DD.json`, modo `0640`, dueño `madypack`, grupo `madypack-exportes`. El lector es la cuenta `mady-hub`, que es miembro de `madypack-exportes`.
- **Grupo y mecanismo:** la unidad pone `EXPORT_COTIZACIONES_GRUPO=madypack-exportes` y `SupplementaryGroups=madypack-exportes`. El proceso sigue siendo `madypack`; el grupo entra como suplementario, sin ser miembro permanente y sin root. Así `os.chown` puede asignarlo al archivo. Descartado: agregar `madypack` al grupo (le daría al proceso de la app acceso de grupo a todo lo de `madypack`, incluido `produccion.env`), y `StateDirectory` (crea la carpeta con el grupo `madypack` y systemd lo vuelve a poner en cada arranque).

**Decisiones técnicas (y alternativas evaluadas):**
- **`--ayer` en la CLI**, no un `$(date -d yesterday)` en la unidad: la unidad no usa shell. Calcula el día de negocio anterior al momento de correr (`dia_de_ayer`, en `domain`). Excluyente con `--fecha`.
- **`Persistent=true`**: si el servidor estuvo apagado a las 06:00, corre al arrancar. Es seguro porque `--ayer` calcula el día al momento de correr: el archivo sigue siendo el del día anterior correcto.
- **Zona explícita en `OnCalendar`** (`America/Argentina/Buenos_Aires`): DevOps verificó que systemd 239 la acepta.
- **Hora de las 06:00:** a las 00:00 (hora de Argentina) el día de negocio ya cerró, así que a las 06:00 está completo y deja dos horas de margen antes del reporte de las 08:05.
- **Misma cuenta y mismo entorno que `madypack-respaldo`** (`madypack`, `/etc/madypack/produccion.env`): es la única cuenta que puede leer la base (archivo 600 con `-wal` y `-shm`).
- Descartado: un cron o un timer en otra cuenta (no puede leer la base), o un export desde el frontend (no se publica nada del frontend).

**Instalar (DevOps de vps-mady, con OK del dueño).** Copiar los archivos de `deploy/` y verificar su sha256 contra el repo. **El orden importa:** el grupo, la cuenta lectora y la carpeta van ANTES de instalar el timer; con `SupplementaryGroups` un grupo inexistente hace fallar la unidad (status 216/GROUP).

```
# 1. Grupo, cuenta lectora y carpeta (antes que nada)
groupadd madypack-exportes
usermod -aG madypack-exportes mady-hub            # cuenta lectora del hub (la crea DevOps)
install -d -o madypack -g madypack-exportes -m 2750 /var/lib/madypack-exportes
# 2. Unidad y timer
install -m 644 deploy/madypack-export-cotizaciones.service deploy/madypack-export-cotizaciones.timer /etc/systemd/system/
systemctl daemon-reload
# Prueba en seco (abajo) ANTES de activar el timer.
systemctl enable --now madypack-export-cotizaciones.timer
systemctl list-timers 'madypack-export-cotizaciones*'
```

**Prueba en seco** (la hace DevOps, con privilegios, como la cuenta de la unidad; la cuenta tiene shell `/sbin/nologin`). No hace falta ninguna regla de sudoers: se ejecuta con `sudo -u` desde una cuenta con privilegios o como root. Escribe en una carpeta de prueba, no en la de producción:

```
install -d -o madypack -g madypack -m 750 /var/tmp/export-prueba
# El archivo es root:root 0600. systemd lo lee igual que la unidad (como root, sin ejecutarlo como shell ni
# imprimirlo) y corre el comando con la cuenta de la unidad, que no puede leerlo. Confirmado por DevOps.
systemd-run --quiet --pipe --wait --collect -p User=madypack -p Group=madypack \
  -p SupplementaryGroups=madypack-exportes -p EnvironmentFile=/etc/madypack/produccion.env \
  -p Environment=EXPORT_COTIZACIONES_RUTA=/var/tmp/export-prueba \
  -p Environment=PYTHONPATH=/opt/apache/madypack/current \
  /opt/apache/madypack/venv/bin/python -m src.infrastructure.cli.exportar_cotizaciones --ayer
ls -l /var/tmp/export-prueba && cat /var/tmp/export-prueba/*.json
rm -r /var/tmp/export-prueba
```

Si la salida muestra `export escrito en ...` y un JSON con `version`, `fecha`, `total` y `por_estado`, sin nombres ni correos, la prueba está bien.

**Rollback:** `systemctl disable --now madypack-export-cotizaciones.timer`; `rm /etc/systemd/system/madypack-export-cotizaciones.{service,timer}`; `systemctl daemon-reload`. Los archivos ya escritos en `/var/lib/madypack-exportes` no se tocan: son historial.

**Lista de verificación para DevOps:**

- [x] La cuenta `madypack` lee la base (ya confirmado en la lista del resumen: `madypack:madypack 600`, con `-wal` y `-shm`).
- [x] Zona horaria `America/Argentina/Buenos_Aires` aceptada por systemd 239 en `OnCalendar`.
- [ ] **Antes de instalar el timer:** crear el grupo `madypack-exportes`, la cuenta lectora `mady-hub` dentro del grupo, y la carpeta `/var/lib/madypack-exportes` (`madypack:madypack-exportes`, `2750`). Sin el grupo, la unidad no arranca.
- [ ] Prueba en seco como `madypack` (comandos de arriba), con salida sin datos personales. La prueba escribe en `/var/tmp`, sin grupo.
- [ ] Confirmar que `mady-hub` lee `/var/lib/madypack-exportes/AAAA-MM-DD.json` (y no lee nada más de la carpeta).
- [ ] Instalar la unidad y el timer, con OK del dueño, después del merge y del despliegue (el módulo con `--ayer` tiene que estar en el release de producción antes de que el timer corra).
- [ ] Verificar la primera ejecución a las 06:00 del día siguiente: `journalctl -u madypack-export-cotizaciones.service` y que aparezca `/var/lib/madypack-exportes/AAAA-MM-DD.json` del día anterior.
- [ ] Confirmar que `madypack.service` y `madypack-respaldo` no cambian por esto (la unidad solo lee la base y escribe en su carpeta).

### Estado del último respaldo (ultimo-respaldo.json)

Cuando el respaldo diario termina bien, `madypack-respaldo.service` escribe `/var/lib/madypack-exportes/ultimo-respaldo.json` con la hora UTC de la copia (`{"respaldo_utc": "AAAA-MM-DDTHH:MM:SSZ", "version": 1}`). Solo la hora: sin nombre de archivo, sin ruta y sin contenido. El contrato para mady-hub está en `docs/referencia/estado-respaldo.md`.

- **Cómo se engancha:** `ExecStartPost` de la unidad de respaldo. En una unidad `oneshot`, systemd lo ejecuta solo si `ExecStart` sale con 0. Así, si el respaldo o el cifrado fallan, el archivo queda viejo y el hub avisa. Se descartó escribirlo dentro de `respaldar_base`: habría que cuidar ese caso en dos lugares.
- **Cómo escribe:** la misma escritura del export (`escribir_atomico` y `resolver_grupo`, sin duplicar código): grupo `madypack-exportes`, modo `0640`, reemplazo atómico.
- **Por qué `SupplementaryGroups`:** igual que el export. El proceso sigue siendo `madypack`; el grupo entra como suplementario para que `chown` lo pueda asignar, sin root ni membresía permanente.
- **El grupo debe existir antes de recargar la unidad.** Si no existe, systemd no arranca la unidad (status 216/GROUP) y el respaldo diario falla. El grupo `madypack-exportes` (gid 982) ya existe en vps-mady desde el 08/11/2026, creado por DevOps junto con la cuenta `mady-hub` (uid 985).

**Instalar o recargar (DevOps, con OK del dueño, después del merge y del despliegue de producción):**

```
getent group madypack-exportes                      # tiene que existir; si no, no seguir
cp -p /etc/systemd/system/madypack-respaldo.service /root/madypack-respaldo.service.anterior   # copia para el rollback
install -m 644 deploy/madypack-respaldo.service /etc/systemd/system/madypack-respaldo.service
systemctl daemon-reload
# El timer no cambia. No correr el respaldo a mano sin OK del dueño: crea una copia nueva.
```

**Rollback:** `install -m 644 /root/madypack-respaldo.service.anterior /etc/systemd/system/madypack-respaldo.service`; `systemctl daemon-reload`. Si se quiere volver al estado sin archivo, borrar `/var/lib/madypack-exportes/ultimo-respaldo.json`. El grupo no hace falta quitarlo: no afecta a nada más.

**Ruta de actualización (si el respaldo diario ya está instalado cuando llegue este cambio).** Hoy el respaldo diario no está instalado en producción: el único respaldo es el hecho a mano el 06/11, sin cifrar. El dueño lo instala con la versión del release actual de develop, que todavía no trae este cambio. Este cambio llega con el próximo release de producción.

- **Hasta ese momento, `ultimo-respaldo.json` no existe.** Ausente no significa "respaldo al día": el lector lo trata como sin dato.
- **Si el respaldo diario ya está instalado cuando llegue este cambio:** reinstalar la unidad (para que traiga `SupplementaryGroups` y el paso que escribe `ultimo-respaldo.json`), `systemctl daemon-reload`, y una corrida de prueba. La corrida de prueba crea una copia nueva: va con OK del dueño.
- **El procedimiento "Respaldo diario" de arriba no cambia.** DevOps lo sigue tal cual, adaptando solo el grupo de `/var/lib/madypack-cifrados` si `respaldo-lector` no existe.

**Lista de verificación para DevOps (estado del respaldo):**

- [x] Grupo `madypack-exportes` (gid 982) y cuenta `mady-hub` (uid 985) creados. Confirmado 08/11/2026.
- [ ] Grupo `madypack-exportes` existe antes de recargar `madypack-respaldo.service` (comando `getent` de arriba).
- [ ] Recargar `madypack-respaldo.service` con la unidad nueva (`daemon-reload`), después del merge y del despliegue, con OK del dueño.
- [ ] Verificar después del próximo respaldo diario (03:30): `/var/lib/madypack-exportes/ultimo-respaldo.json` existe, con `respaldo_utc` reciente y permisos `-rw-r----- madypack madypack-exportes`.
- [ ] Confirmar que `mady-hub` lo lee (y no lee otros archivos de la carpeta).

### Copia en Cloudflare R2 (decisión del dueño, 05/12/2026; activa desde el 11/12/2026)
La copia **ya cifrada con age** se sube a un bucket de R2 (`madypack-respaldos`, bloqueo de 30 días y borrado automático a los 35 (dueño, 29/12/2026), configurados en el panel de Cloudflare, no en el código). En el servidor siguen las últimas 14 copias diarias. Procedimiento completo y pasos del dueño: `docs/seguridad/procedimiento-respaldo-r2.md` (repo `mady`).

**En el servidor la subida la hace otra tarea, `respaldo-r2`**, que no se versiona en este repo. Lo que sigue describe la versión de este repo, que quedó como borrador sin instalar.

- **Código:** `src/infrastructure/cli/subir_respaldo_r2.py`, solo biblioteca estándar (firma SigV4 con `hmac` y `hashlib`, `urllib`): **no agrega dependencias** al servidor ni a `requirements`.
- **Unidades (borrador):** `deploy/madypack-respaldo-r2.service` (oneshot, usuario `madypack`) y `deploy/madypack-respaldo-r2.timer` (04:00, después del respaldo de las 03:30).
- **Credenciales:** `/etc/madypack/r2.env` (600, root) con `R2_ENDPOINT`, `R2_BUCKET`, `R2_ACCESS_KEY_ID` y `R2_SECRET_ACCESS_KEY`; la unidad lo lee con `EnvironmentFile=-` (el guion lo hace opcional). **Sin ese archivo está apagado**: sale con 0 y no toca el respaldo local.
- **Qué sube y qué no:** solo los `madypack-*.db.age`. Nunca la base en claro ni el `.sha256`. Nunca borra ni sobrescribe: `HEAD` primero (si existe, no se toca; con otro tamaño es un error) y `PUT` con `If-None-Match: *`.
- **Estado para el parte:** escribe `ultimo-respaldo-r2.json` en la carpeta del export con `ultima_copia_utc`, `edad_horas` y `estado`: `ok`; `alerta` (a más de 36 h o sin copia en R2); `apagado` (falta la configuración de R2, sale con 0); `sin_origen` (la carpeta de copias no existe o no tiene ningún `.db.age`, sale con 1). No hay `OnFailure=`: la alerta es el parte diario.
- **Carpeta de origen:** `R2_ORIGEN`, por defecto `/var/lib/respaldo-externo/madypack` (madypack:respaldo-externo 2750, confirmada por DevOps).
- **Rollback:** `systemctl disable --now madypack-respaldo-r2.timer` y borrar `/etc/madypack/r2.env`; para cortar el acceso, revocar el token en el panel.

### Modo del CTA: `ES_WHATSAPP` debe valer lo mismo en `instalar.env` y en el backend (épica #474)
Nombre del dueño (12/12/2026): `ES_WHATSAPP`, `true` = WhatsApp directo (por defecto), `false` = Chatwoot (chat widget). Los nombres viejos (`MADY_CTA_ASISTIDO`, `MADY_CTA_FILTRO`, `IS_CTA_ASISTIDO`, `CTA_ASISTIDO`, `CTA_FILTRO`) no se traducen: si están, la instalación o el arranque fallan y nombran `ES_WHATSAPP`.
Son **dos variables en dos lugares** y las dos son booleanas (`true` o `false` en minúsculas; vacía o ausente = `false`):

| Variable | Dónde | Qué decide | Cómo se aplica |
|---|---|---|---|
| `ES_WHATSAPP` | `instalar.env` | qué HTML y JS se publican (bloques `mp-cta:*`, `formulario-config.js`) | **reinstalar** el release; si Cloudflare cachea el JS, purgar `formulario-config.js` |
| `ES_WHATSAPP` | entorno del backend (`produccion.env`) | la entrega del WhatsApp por correo (la ruta `POST /api/consultas` se retiró en #124) | **reiniciar** el servicio |

**Se activan juntas:** la ruta `POST /api/consultas` ya no existe, así que el chequeo automático no puede confirmar que backend y sitio coincidan. El orden de activación queda pendiente de decisión del dueño.

**Qué verifica el instalador** (nada de esto depende del backend): `ES_WHATSAPP` debe ser `true` o `false`; cualquier línea con `mp-cta` que no sea un marcador válido (en una línea propia, `<!-- mp-cta:original -->`, `<!-- mp-cta:filtro -->` o `<!-- /mp-cta -->`, o su forma `/* … */` dentro de un `<script>`) aborta con el archivo y la línea; al terminar no puede quedar `__CTA_FILTRO__` ni un marcador `mp-cta` sin resolver en lo que se publica. Si algo falla, no se activa ningún release.
**Chequeo automático de la coincidencia:** el instalador no lee el entorno del backend (es otro archivo, y puede tener secretos), así que no puede comparar. El chequeo lee desde afuera el modo que publica la página (`ctaFiltro` o `ctaAsistido` en `formulario-config.js`) e informa la coincidencia como no verificada. Ver `docs/referencia/cta-modo.md`.

## Reenvío de mails pendientes (borrador, sin instalar)

El formulario responde antes de que salga el mail (#179). Si el envío al aviso de MadyPack falla dos veces seguidas,
la cotización queda guardada con el mail en «pendiente» y el log registra un ERROR con su id. Para reenviarlos:
`src.infrastructure.cli.reenviar_pendientes --confirmar`.

Las unidades `madypack-reenviar-pendientes.service` y `madypack-reenviar-pendientes.timer` (cada 15 min) están en
`deploy/` como **borrador**: DevOps las instala aparte, después de revisar el plan. Sin instalarlas, los pendientes se
reenvían a mano.

Si la salida dice «omitidos (en curso en otro proceso)», es la guarda normal: otro proceso (el respaldo o el export) ya tiene esa cotización reclamada. No es una alarma.

Al reiniciar (`systemctl restart`), el proceso espera hasta 20 s a los envíos en curso. Systemd espera 90 s antes de
matar el grupo. Lo que no alcanza a salir queda pendiente y lo toma el reenvío.
