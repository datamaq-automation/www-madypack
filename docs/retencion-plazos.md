# Retención de datos de cotizaciones: plazos, borrado y despliegue

Plazos (SPEC 14, `docs/specs/14-retencion-cotizaciones.md` en el repo `mady`; el dueño confirmó 12 meses el 26/11/2026,
según la orquestadora): datos personales de las cotizaciones, **12 meses**; hash de IP, **90 días**. La política
pública promete 12 meses con eliminación, y el código la cumple: **borra**, no anonimiza. Trabajo de referencia: #11.

## Qué se conserva y cuánto
| Dato | Plazo | Qué pasa al vencer |
|---|---|---|
| La cotización (nombre, empresa, correo, celular, mensaje, pedido y demás campos) | 12 meses desde la creación (`RETENCION_COTIZACIONES_MESES=12`) | La fila se **borra**, con `secure_delete` y el `-wal` truncado: el dato no queda en el archivo. |
| Hash de IP (`ip_hash`) | 90 días desde la creación (`ip_hash_hasta`) | La columna se vacía. |
| Intentos de límite por IP (tabla `intentos`) | 90 días | Se borran. |
| Exportes diarios (`AAAA-MM-DD.json`) | 12 meses | Se borran los de días anteriores al día del corte (`--exportes`). |
| Respaldos de la base (`madypack-*.db`) | 12 meses desde la toma | Se borran. Un respaldo tomado después del corte puede contener datos ya vencidos hasta que él mismo venza. |

Alternativa descartada: **anonimizar** (vaciar los datos personales y conservar la fila con fecha, estado, origen y valor, como
hizo el código entre el 23/11 y este cambio). Ventaja: los conteos históricos no cambian. Desventaja: la política pública
dice que los datos se eliminan y habría que cambiar ese texto (revisión legal, #19). Queda como opción del dueño en #11.

## Cómo funciona el job
- Comando: `python -m cotizaciones.infrastructure.retencion [--simular] [--db RUTA] [--exportes CARPETA] [--respaldos CARPETA] [--ahora ISO]`.
- **No corre solo**: no se ejecuta al importar ni al arrancar la app.
- `--simular` cuenta lo que haría y no toca nada (abre la base en solo lectura). La salida son conteos y fechas, nunca datos personales.
- El plazo viene de `RETENCION_COTIZACIONES_MESES`. Cada fila guarda su vencimiento al crearse, así que cambiar la variable afecta solo a las cotizaciones nuevas.
- Filas con fecha ilegible: no se tocan y se informan en `filas con fecha ilegible`.
- Fronteras: el vencimiento es inclusivo (al llegar al instante de `retencion_hasta`, la fila ya se borra).

## Fases de despliegue
1. **Simulación**: se puede correr cuando se decida, porque no cambia nada.
2. **Borrado real**: con el plazo de 12 meses coincide con lo que promete la política publicada, así que no hay compuerta legal pendiente. Igual lleva: respaldo verificado (`systemctl start madypack-respaldo.service`), una simulación previa revisada y OK del dueño en la sesión de DevOps.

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
- **Recuperar datos borrados por error**: no hay forma desde la base. Solo desde un respaldo previo, deteniendo `madypack.service`, y decidido caso por caso (contradice la política).
