# Retención de datos de cotizaciones: plazos, purga y despliegue

Decisión del dueño (23/11/2026): datos personales de las cotizaciones, **24 meses**; hash de IP, **90 días**.
Trabajo de referencia: #11 y SPEC 14 (`docs/specs/14-retencion-cotizaciones.md` en el repo `mady`).

## Qué se conserva y cuánto
| Dato | Plazo | Qué pasa al vencer |
|---|---|---|
| Nombre, empresa, correo, celular, mensaje y pedido | 24 meses desde la creación (`RETENCION_COTIZACIONES_MESES=24`) | La fila se **anonimiza**: esos campos quedan vacíos y la clave pasa a `purgada-<id>`. La fila sigue: fecha, estado, origen, atribución y valor. |
| Hash de IP (`ip_hash`) | 90 días desde la creación (`ip_hash_hasta`) | La columna se vacía. |
| Intentos de límite por IP (tabla `intentos`) | 90 días | Se borran. |
| Exportes diarios (`AAAA-MM-DD.json`) | Sin vencimiento | No se tocan: son agregados por día, sin datos personales. |
| Respaldos de la base (`madypack-*.db`) | 24 meses desde la toma | Se borran. Un respaldo tomado antes del corte puede contener datos ya vencidos hasta que él mismo venza. |

Por qué anonimizar y no borrar la fila: el export diario cuenta cotizaciones por fecha, estado, canal y valor. Si la fila se quitara, el conteo de un día cambiaría al pasar el plazo. Anonimizando, los conteos del export no cambian (lo verifica `tests/infrastructure/test_purga_cotizaciones.py::test_el_export_del_dia_no_cambia_despues_de_la_purga`).

## Cómo funciona el job
- Comando: `python -m cotizaciones.infrastructure.retencion [--simular] [--db RUTA] [--respaldos CARPETA] [--ahora ISO]`.
- **No corre solo**: no se ejecuta al importar ni al arrancar la app. Hoy no hay ningún timer instalado.
- `--simular` cuenta lo que haría y no toca la base (la abre en solo lectura). Su salida son conteos y fechas, nunca datos personales.
- El plazo viene de `RETENCION_COTIZACIONES_MESES`. Cada fila guarda su vencimiento al crearse, así que cambiar la variable afecta solo a las cotizaciones nuevas.
- Filas con fecha ilegible: no se tocan y se informan en `filas con fecha ilegible`.
- Fronteras: el vencimiento es inclusivo (al llegar al instante de `retencion_hasta`, la fila ya se anonimiza).

## Fases de despliegue (compuerta)
1. **Simulación**: se puede correr cuando se decida, porque no cambia nada.
2. **Borrado real (anonimización)**: **no se activa** hasta que se cumplan las dos condiciones:
   - el texto público de la política de privacidad diga **24 meses** (hoy dice 12, ver abajo), y
   - el dueño haya revisado ese texto.
   Hasta entonces no se activa ninguna corrida real, aunque la simulación sí puede correr.
3. Antes de la primera corrida real: respaldo verificado (`systemctl start madypack-respaldo.service`) y OK del dueño en la sesión de DevOps.

## Retención de logs de acceso (confirmada por DevOps)
- **Apache**: los `access_log` rotan a diario con **15 copias** (unos 15 días). La IP queda en claro en esos logs.
- **journald**: unos **5 días**.
- **Política resultante**: los logs de acceso se conservan **hasta 15 días**. El hash de IP en la base se conserva **90 días**.
- No hace falta una rotación nueva a 90 días: la retención real de los logs ya es más corta.

## Texto propuesto para la política de privacidad (para revisión legal; no publicado)
> **Plazos de conservación.** Los datos que nos envía con una cotización (nombre, empresa, correo electrónico, teléfono, mensaje y detalle del pedido) se conservan durante 24 meses desde la fecha de envío. Vencido ese plazo, los datos personales se eliminan y solo queda un registro sin identificación para fines estadísticos. La dirección IP se guarda de forma cifrada (hash) durante 90 días, con fines de seguridad contra envíos automatizados, y luego se elimina. Los registros de acceso del servidor (que incluyen la dirección IP) se conservan hasta 15 días.

## Estado de la política publicada
La política publicada promete **12 meses** (`RETENCION_COTIZACIONES_MESES=12` en el texto legal). Este documento cambia el plazo a 24 meses, por decisión del dueño del 23/11. El texto público se cambia solo después de la revisión legal del dueño. Hasta entonces, la purga real no se activa (ver Fases).

## Plan de despliegue y rollback (para DevOps y el dueño; no ejecutado)
Plan, sin ejecutar. Todo paso que toca el servidor lleva OK previo del dueño y `curl -4` a `https://madypack.com.ar/` y `/api/salud` antes y después.
1. **Despliegue del código** (release con esta rama): `scripts/desplegar-produccion.sh` desde la PC del dueño. No activa nada.
2. **Simulación**: unidad y timer de `deploy/retencion-diaria.service.ejemplo` y `.timer.ejemplo`, en modo `--simular`, con `User=madypack`, `EnvironmentFile=/etc/madypack/produccion.env`, rutas explícitas (`--respaldos /var/lib/madypack/respaldos`) y horario 04:15 ART. Verificar: `Result=success` y `anonimizadas (se harían): N`.
3. **Borrado real**: solo con la compuerta cumplida (ver Fases). Quitar `--simular` en el servicio.
- **Rollback**: `systemctl disable --now madypack-retencion.timer`, borrar las unidades, `daemon-reload`. Volver a simulación: restituir `--simular`.
- **Recuperar datos anonimizados por error**: no hay forma de recuperarlos desde la base. Solo desde un respaldo previo, deteniendo `madypack.service`, y decidido caso por caso (contradice la política).
