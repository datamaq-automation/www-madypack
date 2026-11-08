# Export diario agregado de cotizaciones

Archivo JSON con el conteo diario de cotizaciones, para que mady-hub lo lea. No contiene datos personales:
ni nombres, correos, teléfonos, direcciones ni contenido del pedido.

## Esquema (versión 1)

| Campo | Tipo | Descripción |
|---|---|---|
| `version` | entero | Versión del esquema. Hoy `1`. Si cambia, cambia este número. |
| `fecha` | texto `AAAA-MM-DD` | Día de negocio (Argentina, UTC-3) al que corresponde el conteo. |
| `total` | entero | Cantidad de cotizaciones de ese día. Es la suma de `por_estado`. |
| `por_estado` | objeto | Cantidad por estado del mail (`estado_mail`). Siempre trae `pendiente` y `enviado`, aunque valgan 0. Si aparece otro estado, se suma con su nombre. |

Ejemplo:

```json
{
  "fecha": "2026-10-22",
  "por_estado": {
    "enviado": 2,
    "pendiente": 1
  },
  "total": 3,
  "version": 1
}
```

Las claves se escriben ordenadas. Con los mismos datos, el archivo es idéntico byte a byte.

## Archivo por fecha

Cada día escribe su propio archivo: `<directorio>/AAAA-MM-DD.json`, con la fecha de negocio. Así queda historial y mady-hub lee un archivo por día, o un rango de archivos.

- Sin `EXPORT_COTIZACIONES_RUTA`, el directorio es `datos/exportes/`.
- Si la variable apunta a una carpeta existente, se usa esa carpeta.
- Si apunta a un archivo, se usa su carpeta; el nombre del archivo que se da se ignora y el nombre sale de la fecha.

## Comando

    python -m cotizaciones.infrastructure.exportar_cotizaciones [--fecha AAAA-MM-DD | --ayer]

- Sin `--fecha` ni `--ayer`, usa el día de hoy en Argentina.
- `--ayer`: el día de negocio anterior al momento de correr. Es el que usa el timer diario. Excluyente con `--fecha`.
- Lee la base en solo lectura: nunca la crea ni la modifica. Si el archivo de la base no existe, falla.
- Escribe el archivo del día de forma atómica, con modo `0640` (dueño lee y escribe, grupo lee). Repetir la misma fecha deja el mismo archivo, byte a byte.
- Antes del reemplazo final, al temporal se le pone el grupo (si hay `EXPORT_COTIZACIONES_GRUPO`) y el modo. Si algo falla, el temporal se borra.
- Variables:
  - `RUTA_BASE_DATOS`: la base SQLite. Default: `datos/madypack.db`.
  - `EXPORT_COTIZACIONES_RUTA`: directorio de salida, o un archivo cuya carpeta se usa. Default: `datos/exportes/`. Está fuera de `frontend/`, así que no se publica.
  - `EXPORT_COTIZACIONES_GRUPO`: grupo del sistema que lee los archivos (mady-hub lee por permisos de grupo). Vacía o ausente: el archivo queda con el grupo del proceso. Si está definida y el grupo no existe, el comando falla sin escribir nada.

## Permisos

- Archivo: `0640`, dueño `madypack`, grupo `madypack-exportes`. `madypack` lee y escribe; el grupo, solo lee; los demás no leen nada.
- Carpeta: `/var/lib/madypack-exportes`, creada por DevOps antes de instalar el timer, con dueño `madypack`, grupo `madypack-exportes` y modo `2750`. Los archivos nuevos heredan el grupo.
- El lector de mady-hub es la cuenta `mady-hub`, miembro del grupo `madypack-exportes`. Lee el archivo y entra a la carpeta por el grupo.
- El proceso del export corre como `madypack` con `madypack-exportes` como grupo suplementario (no es miembro permanente). Así `chown` puede asignar el grupo al archivo sin root. Si el grupo no pertenece al proceso, el cambio de grupo falla y no se escribe nada.

## Cuándo queda listo el archivo

Un timer (`madypack-export-cotizaciones.timer`, borrador en `deploy/`) corre el comando con `--ayer` **todos los días a las 06:00, hora de Argentina**.

- El archivo del día **X** queda escrito a las **06:00 del día X+1** (hora de Argentina). A esa hora el día de negocio ya cerró (00:00), así que el conteo está completo.
- Con `Persistent=true`, si el servidor estuvo apagado a las 06:00, el archivo se escribe al arrancar. Como `--ayer` calcula el día al momento de correr, el archivo sigue siendo el del día anterior correcto.
- Repetir el comando para el mismo día da el mismo archivo, byte a byte.
- Los días anteriores a la programación solo existen si alguien los generó a mano con `--fecha`. Quien lee tiene que tolerar que falte un día.

## Foto del momento

El archivo es una **foto** tomada al correr el comando. El estado de envío del mail (`estado_mail`) puede cambiar después (por ejemplo, de `pendiente` a `enviado`), y el archivo de ese día **no se reescribe solo**. Quien necesite el estado actual tiene que consultarlo por otro lado, o pedir que se regenere el día.

## Ubicación en producción

- Carpeta de salida: `/var/lib/madypack-exportes` (`EXPORT_COTIZACIONES_RUTA`). La crea DevOps antes de instalar el timer, con dueño `madypack`, grupo `madypack-exportes` y modo `2750`. Está fuera de los releases.
- Dueño de los archivos: `madypack`. Grupo: `madypack-exportes`. Modo `0640`.
- Lector: la cuenta `mady-hub`, miembro de `madypack-exportes`.
- `EXPORT_COTIZACIONES_GRUPO=madypack-exportes` y `SupplementaryGroups=madypack-exportes` van en la unidad.
- En la misma carpeta hay también `ultimo-respaldo.json`, con la hora UTC del último respaldo bueno (ver `docs/estado-respaldo.md`). No es un export: quien lea los exports mira solo el patrón `AAAA-MM-DD.json`.
