# Retención de datos de cotizaciones: plazos, borrado y despliegue

Plazos (SPEC 14, docs/specs/14-retencion-cotizaciones.md en el repo `mady`; el dueño confirmó 12 meses el 26/11/2026,
según la orquestadora): datos personales de las cotizaciones, **12 meses**; hash de IP, **90 días**. El código
**borra**, no anonimiza. El texto de la política publicada todavía no dice lo mismo en todo: las diferencias están
nombradas en `tests/unit/test_plazos_politica.py`. Trabajo de referencia: #11 y #57.

## Qué se conserva y cuánto
| Dato | Plazo | Qué pasa al vencer |
|---|---|---|
| La cotización (nombre, empresa, correo, celular, mensaje, pedido y demás campos) | 12 meses desde la creación (`RETENCION_COTIZACIONES_MESES=12`) | La fila se **borra**, con `secure_delete` y el `-wal` truncado: el dato no queda en el archivo. |
| Hash de IP (`ip_hash`) | 90 días desde la creación (`ip_hash_hasta`) | La columna se vacía. |
| Intentos de límite por IP (tabla `intentos`) | 90 días | Se borran. |
| Exportes diarios (`AAAA-MM-DD.json`) | sin plazo (decisión del dueño, 07/12/2026) | No se borran: solo tienen conteos, sin datos personales. `--exportes` se acepta por compatibilidad y no borra nada. |
| Respaldos de la base en el servidor (`madypack-*.db`) | las últimas 14 copias diarias (`--conservar 14` en `deploy/madypack-respaldo.service`) | El respaldo diario borra las más viejas; la retención además borra las de más de 12 meses. Un respaldo puede contener datos ya vencidos hasta que él mismo venza. |
| Copias cifradas en Cloudflare R2 (`madypack-*.db.age`) | unos 35 días (dueño, 29/12/2026; subida activa desde el 11/12/2026) | Las borra solo Cloudflare, con una regla del depósito. Los primeros 30 días están bloqueadas: nadie las puede borrar ni cambiar. Pueden contener datos ya vencidos o suprimidos hasta que vencen. |

Alternativa descartada: **anonimizar** (vaciar los datos personales y conservar la fila con fecha, estado, origen y valor, como
hizo el código entre el 23/11 y este cambio). Ventaja: los conteos históricos no cambian. Desventaja: la política pública
dice que los datos se eliminan y habría que cambiar ese texto (revisión legal, #19). Queda como opción del dueño en #11.

## Cómo funciona el job
- Comando: `python -m src.infrastructure.cli.retencion [--simular] [--db RUTA] [--exportes CARPETA] [--respaldos CARPETA] [--ahora ISO]`.
- **No corre solo**: no se ejecuta al importar ni al arrancar la app.
- `--simular` cuenta lo que haría y no toca nada (abre la base en solo lectura). La salida son conteos y fechas, nunca datos personales.
- El plazo viene de `RETENCION_COTIZACIONES_MESES`. Cada fila guarda su vencimiento al crearse, así que cambiar la variable afecta solo a las cotizaciones nuevas.
- Filas con fecha ilegible: no se tocan y se informan en `filas con fecha ilegible`.
- Fronteras: el vencimiento es inclusivo (al llegar al instante de `retencion_hasta`, la fila ya se borra).

## Fases de despliegue
1. **Simulación**: se puede correr cuando se decida, porque no cambia nada.
2. **Borrado real**: la política publicada todavía dice que la eliminación no es automática, así que el texto se corrige antes de darlo por activo (#57). Además lleva: respaldo verificado (`systemctl start madypack-respaldo.service`), una simulación previa revisada y OK del dueño en la sesión de DevOps.

## Retención de logs de acceso (confirmada por DevOps)
- **Apache**: los `access_log` rotan a diario con **15 copias** (unos 15 días). La IP queda en claro en esos logs.
- **journald**: unos **5 días**.
- **Política resultante**: los logs de acceso se conservan **hasta 15 días**. El hash de IP en la base se conserva **90 días**.

## Plan de despliegue y rollback (para DevOps y el dueño; no ejecutado)
Todo paso que toca el servidor lleva OK previo del dueño y `curl -4` a `https://madypack.com.ar/` antes y después.
1. **Despliegue del código** (release con esta rama): `scripts/desplegar-produccion.sh` desde la PC del dueño. No activa nada.
2. **Simulación**: unidad y timer de `deploy/retencion-diaria.service.ejemplo` y `.timer.ejemplo`, en modo `--simular`, con `User=madypack`, `EnvironmentFile=/etc/madypack/produccion.env`, rutas explícitas y horario 04:15 ART. Verificar: `Result=success` y `cotizaciones se borrarían: N`.
3. **Borrado real**: quitar `--simular` del servicio, con OK del dueño.
- **Rollback**: `systemctl disable --now madypack-retencion.timer`, borrar las unidades, `daemon-reload`. Volver a simulación: restituir `--simular`.
- **Recuperar datos borrados por error**: no hay forma desde la base. Solo desde un respaldo previo, deteniendo `madypack.service`, y decidido caso por caso (contradice la política). Al restaurar, volver a eliminar lo ya suprimido: `docs/guias/supresion-a-pedido.md`, «Si se restaura una copia».

## Retención en el release

Qué cambia al salir el release con la retención nueva (`develop`) frente al release actual (4573738), y el orden seguro.

**Qué cambia en el esquema.** La migración corre sola al arrancar el backend (`RepositorioSQLite` llama a `esquema.migrar`).
Agrega seis columnas: `version_precios`, `retencion_hasta`, `ip_hash_hasta`, `purgada_en`, `estado_comercial` y
`primera_respuesta_en`. Para las filas que ya existen completa `retencion_hasta` e `ip_hash_hasta` a partir de `creada_en`
(12 meses y 90 días); no borra ni reescribe ningún dato. `estado_comercial` queda en `nueva` por defecto.

**Qué cambia en el borrado.** La purga real (sin `--simular`) borra las cotizaciones vencidas, vacía el hash de IP
vencido (90 días), borra los intentos de límite de más de 90 días y borra respaldos anteriores al corte. Los exportes no se borran (sin plazo, solo conteos).
El release actual borra cotizaciones por `creada_en` y no trata el hash de IP. Los borrados no se pueden deshacer.

**Compatibilidad de la CLI.** `--exportes` y `--respaldos` siguen aceptados en `develop` y en el release actual, así que
la unidad vigente (`--simular --exportes … --respaldos …`) no falla con el release. La prueba
`test_retencion_cli.py` lo verifica. El modo `--simular` no borra ni anonimiza nada: no escribe en la base (conexión de
solo lectura) y no borra archivos; lo prueban `test_retencion_cli.py` y `test_retencion_base.py`.

**Orden seguro:**

1. **Respaldo.** Antes del release, tomar un respaldo de la base con `src.infrastructure.cli.respaldar_base` (API de
   backup de SQLite, con `integrity_check`), guardado fuera del repo. Es la única vía de vuelta si la purga borra de más.
2. **Migración.** Es el primer arranque del backend con el release nuevo. Verificar que las seis columnas existen
   (`PRAGMA table_info(cotizaciones)`) y que el backend responde `curl -4` a `madypack.com.ar`.
3. **Release.** Cambiar `current` al release nuevo con OK del dueño. Rollback: volver al release anterior.
4. **Ajuste de la unidad.** No hace falta para que corra. La unidad sigue con `--simular`.
5. **Simulación.** Dejar la unidad en `--simular` durante al menos una corrida nocturna. Revisar los conteos de la salida:
   cotizaciones, hashes de IP, intentos, exportes y respaldos que se borrarían.
6. **Decisión del dueño.** Solo con los conteos revisados y el respaldo del paso 1, el dueño decide quitar `--simular`
   de la unidad. Desde esa corrida, la purga borra de verdad.

**Rollback.**

- Antes de cualquier purga real: volver al release anterior (`current`). Las columnas nuevas quedan y no afectan al código
  anterior, porque las inserciones usan lista explícita de columnas y todas tienen valor por defecto o aceptan nulo.
- Si una purga real ya borró filas: volver al release anterior y restaurar el respaldo del paso 1. Lo borrado después
  del respaldo se pierde.
- Quitar las columnas nuevas (`ALTER TABLE … DROP COLUMN`) solo si hace falta, con el SQLite del servidor que lo permita.

**Verificación del rollback (30/11/2026, solo en una base sintética).** Se creó una base con el esquema de `develop` (las
seis columnas) usando el código de `develop`, y después se corrió el código del release 4573738 sobre esa base:

- Alta de dos cotizaciones (`POST /api/cotizaciones`): 200 con `ok: true`.
- Lectura de las filas: sin errores. Exportación del día (`exportar_cotizaciones --fecha`): rc 0, 4 cotizaciones.
- Respaldo (`respaldar_base`): rc 0, copia con `integrity_check` ok.
- Retención con la unidad vigente (`retencion --simular --exportes … --respaldos …`): rc 0, sin borrar nada.
- Restricciones de las columnas nuevas: ninguna es `NOT NULL` sin valor por defecto. `version_precios` y `estado_comercial`
  son `NOT NULL` con default (`''` y `'nueva'`); las otras cuatro aceptan nulo. Integridad de la base: ok.
- Las filas que escribió el release quedan con `retencion_hasta` e `ip_hash_hasta` en nulo. El `develop` las completa en
  su próximo arranque (`completar_vencimientos`), y su purga las calcula en memoria mientras tanto.

Conclusión: el rollback de código a 4573738 **no falla** con las seis columnas nuevas; no hace falta migración de
reversión ni default adicional. Las columnas quedan ahí y el release anterior las ignora. El driver de la verificación
quedó fuera del repo, en la carpeta de trabajo de la sesión.

## Asistente e intentos (06/12/2026)
- **Conversaciones del asistente y mensajes no entendidos:** 12 meses desde la creación (decisión del dueño, 06/12/2026). El plazo es propio (`PLAZO_ASISTENTE_MESES` en `src/domain/cotizaciones/value_objects.py`) y no depende de `RETENCION_COTIZACIONES_MESES`. Cada fila lleva `retencion_hasta`; el job diario de purga las **borra** al vencer (desde `4e56f79`, en `develop`; el release `1ea63fe` de producción todavía no la trae, pero el asistente está apagado allá).
- **Tabla `intentos`:** solo `ip_hash` (HMAC-SHA256 de la IP, con clave, más un sufijo `|asistente` para el contador del asistente) y `marca`; **nunca la IP en claro** (test en `tests/integration/infrastructure/test_plazos_retencion.py`). Se vacía con el plazo de 90 días en la purga y, además, cada escritura borra lo anterior a la ventana de una hora.
- **Estado del bot del chat e ids de los mensajes que atendió:** 7 días (`DIAS_ESTADO_BOT`). Tablas `asistente_bot_estados`, `asistente_bot_mensajes` y `asistente_bot_turnos` (quién atiende cada conversación; la fila se borra al terminar). De cada mensaje se guarda el id de Chatwoot y el de su conversación, **nunca el contenido**; sirven para no contestar dos veces el mismo mensaje. Los borran la purga diaria y la supresión a pedido.
