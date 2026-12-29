# Export diario agregado de cotizaciones

Archivo JSON con el conteo diario de cotizaciones, para que mady-hub lo lea. No contiene datos personales:
ni nombres, correos, teléfonos, direcciones ni contenido del pedido.

## Esquema (versión vigente: 10)

| Campo | Tipo | Descripción |
|---|---|---|
| `version` | entero | Versión del esquema. Hoy `10`. Si cambia, cambia este número. |
| `fecha` | texto `AAAA-MM-DD` | Día de negocio (Argentina, UTC-3) al que corresponde el conteo. |
| `total` | entero | Cantidad de cotizaciones de ese día. Es la suma de `por_estado` y también la de `por_canal`. |
| `por_estado` | objeto | Cantidad por estado del mail (`estado_mail`). Siempre trae `pendiente` y `enviado`, aunque valgan 0. Si aparece otro estado, se suma con su nombre. |
| `por_canal` | objeto | **Desde v2.** Cantidad por canal de origen: `google_ads`, `meta`, `ia`, `organico`, `directo` y `otro`. Siempre trae las seis claves, aunque valgan 0. Su suma es `total`. Sin datos personales. Regla en `backend/src/domain/cotizaciones/canales.py`. |
| `valor_estimado_total` | entero | **Nuevo en v3.** Suma, en ARS sin IVA, del `valor_estimado` de las cotizaciones del día que lo tienen (SPEC 09). `0` si ninguna lo tiene. |
| `cotizaciones_sin_valor` | entero | **Nuevo en v3.** Cuántas cotizaciones del día quedaron con `valor_estimado` en null (sin precio, o anteriores a la función). Con `valor_estimado_total`, permite saber qué parte del día está valorizada. |
| `rechazos_robots` | objeto | **Nuevo en v4.** Envíos descartados ese día por el antirrobots, por motivo: `honeypot` (campo trampa lleno), `rapido` (tiempo de relleno menor al mínimo, o ausente con JavaScript) y `limite` (429 por exceso de envíos por hora desde una misma IP) y, **desde v5**, `minimo` (pedido válido pero con total menor a 1.000 unidades, 422). **Desde v6**, `verificacion` (token de Turnstile rechazado, 422) y `verificacion_no_disponible` (Cloudflare no respondió: el envío **no** se rechaza, se deja pasar y solo se cuenta; no es un rechazo, sirve para ver si el servicio falla). En v4 trae solo los tres primeros y en v5 los cuatro primeros. Siempre trae todos los motivos de su versión, aunque valgan `0`. Un lector tolerante ignora los motivos que no conoce. Solo conteos: sin IP, hash ni contenido. |
| `por_estado_comercial` | objeto | **Nuevo en v7.** Cantidad por estado del seguimiento comercial (ISO 9001): `nueva`, `contactada`, `cotizada`, `ganada`, `perdida`. Siempre trae las cinco claves, aunque valgan 0. Su suma es `total`. Una base anterior al seguimiento cuenta todo como `nueva`. |
| `sin_responder` | entero | **Nuevo en v7.** Cotizaciones del día en `nueva`, sin primera respuesta, con más de 24 horas desde que se crearon (umbral: `--horas-sin-responder`). **Es una foto al momento de exportar**: repetir la fecha más tarde puede dar otro valor. |
| `primera_respuesta_horas_mediana` | número o `null` | **Nuevo en v7.** Mediana, en horas con un decimal, entre la creación y la primera respuesta de las cotizaciones del día que ya tienen respuesta. `null` si ninguna. También es una foto: crece a medida que se responden. |
| `por_canal_entrada` | objeto | **Nuevo en v8** (SPEC 20). Cantidad por canal de entrada de la consulta: `formulario` (cotizador), `correo` («Escribinos», `POST /api/consultas`) y `asistente` («Cotizá online»); **desde v10**, `anuncio` (formulario de un anuncio de Google) y `otro` (un canal que esta versión no conoce). Siempre trae todas las claves de su versión, aunque valgan 0. Su suma es `total`. Es otro eje que `por_canal` (atribución). Una base anterior a la columna cuenta todo como `formulario`. |
| `clics_whatsapp` | objeto | **Nuevo en v8** (SPEC 20). Clics al botón de WhatsApp de ese día (`GET /api/whatsapp`), por canal de atribución: las mismas seis claves que `por_canal`, aunque valgan 0. **No** forman parte de `total`: un clic no es una consulta. Solo conteos: sin IP, hash ni contenido. Una base sin la tabla da todo en 0. |
| `por_canal_tipo_bolsa` | objeto | **Nuevo en v9.** Unidades de bolsa pedidas ese día, por canal de atribución (las seis claves de `por_canal`, aunque valgan 0). Cada canal trae tres dimensiones: `papel`, `manija` y `medida`, con el valor y las unidades (solo los valores que aparecieron). Una cotización con varias líneas suma cada línea. Solo conteos: sin cliente, contacto ni comentarios. Los días anteriores a la v9 no tienen este dato (se puede volver a exportar desde la base mientras no se haya borrado). |

Compatibilidad: la v10 es **solo aditiva**: agrega las claves `anuncio` y `otro` dentro de `por_canal_entrada`. **Desde que se reciban consultas de anuncios, `total` y los demás conteos las incluyen**, y en `por_canal` cuentan como `google_ads`. Esas personas no visitaron el sitio: para compararlo con las visitas, restarle `por_canal_entrada.anuncio`. La v9 es **solo aditiva**: agrega `por_canal_tipo_bolsa` y no cambia ni quita ninguna clave de la v8 (un lector v8 que ignore claves desconocidas lee el archivo igual; lo prueba `test_v7_es_aditiva_un_lector_v6_ve_lo_mismo` en `test_exportes.py`, extendido a v9). Compatibilidad: la v8 es **solo aditiva**: agrega `por_canal_entrada` y `clics_whatsapp` y no cambia ni quita ninguna clave de la v7 (un lector v7 que ignore claves desconocidas lee el archivo igual; lo prueba `test_v8_es_aditiva_un_lector_v7_ve_lo_mismo`). La v7 es **solo aditiva**: agrega las tres claves de arriba y no cambia ni quita ninguna de la v6 (un lector v6 que ignore claves desconocidas lee el archivo igual; lo prueba `test_v7_es_aditiva_un_lector_v6_ve_lo_mismo`). La v6 solo agrega los motivos `verificacion` y `verificacion_no_disponible` dentro de `rechazos_robots`; la v5 solo agrega el motivo `minimo` dentro de `rechazos_robots`; la v4 sigue valiendo como está descrita arriba. La v4 solo agrega `rechazos_robots` a la v3; la v3 solo agrega los dos campos; los de la v2 no cambian de nombre ni de significado. Un lector de v2 que ignore campos desconocidos sigue funcionando; para distinguirla, mirar `version`. Los archivos ya escritos como v2 (o v1) no se reescriben solos.

Ejemplo:

```json
{
  "cotizaciones_sin_valor": 1,
  "rechazos_robots": {"honeypot": 3, "limite": 1, "minimo": 2, "rapido": 5, "verificacion": 0, "verificacion_no_disponible": 0},
  "fecha": "2026-10-22",
  "por_canal": {
    "google_ads": 0,
    "directo": 2,
    "ia": 0,
    "meta": 1,
    "organico": 0,
    "otro": 0
  },
  "por_estado": {
    "enviado": 2,
    "pendiente": 1
  },
  "total": 3,
  "valor_estimado_total": 155000,
  "por_estado_comercial": {"cotizada": 0, "contactada": 0, "ganada": 0, "nueva": 3, "perdida": 0},
  "primera_respuesta_horas_mediana": null,
  "sin_responder": 0,
  "por_canal_entrada": {"anuncio": 0, "asistente": 0, "correo": 1, "formulario": 2, "otro": 0},
  "clics_whatsapp": {"directo": 4, "google_ads": 0, "ia": 0, "meta": 1, "organico": 2, "otro": 0},
  "version": 10
}
```

Las claves se escriben ordenadas. Con los mismos datos y el mismo momento de exportar, el archivo es idéntico byte a byte; `sin_responder` y `primera_respuesta_horas_mediana` dependen del momento (ver arriba).

## Archivo por fecha

Cada día escribe su propio archivo: `<directorio>/AAAA-MM-DD.json`, con la fecha de negocio. Así queda historial y mady-hub lee un archivo por día, o un rango de archivos.

- Sin `EXPORT_COTIZACIONES_RUTA`, el directorio es `datos/exportes/`.
- Si la variable apunta a una carpeta existente, se usa esa carpeta.
- Si apunta a un archivo, se usa su carpeta; el nombre del archivo que se da se ignora y el nombre sale de la fecha.

## Comando

    python -m src.infrastructure.cli.exportar_cotizaciones [--fecha AAAA-MM-DD | --ayer]

- Sin `--fecha` ni `--ayer`, usa el día de hoy en Argentina.
- `--horas-sin-responder N`: umbral de `sin_responder` (default 24). No hace falta cambiar la unidad del timer.
- `--fecha`: sirve también para **regenerar un día que faltó** (por ejemplo, si el timer falló): `--fecha AAAA-MM-DD` reescribe ese archivo con los datos de la base. Es idempotente salvo `sin_responder` y la mediana, que son una foto al momento de exportar.
- `--ayer`: el día de negocio anterior al momento de correr. Es el que usa el timer diario. Excluyente con `--fecha`.
- Lee la base en solo lectura: nunca la crea ni la modifica. Si el archivo de la base no existe, falla.
- Escribe el archivo del día de forma atómica, con modo `0640` (dueño lee y escribe, grupo lee). Repetir la misma fecha deja el mismo archivo salvo los dos campos de seguimiento que dependen del momento.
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
- En la misma carpeta hay también `ultimo-respaldo.json`, con la hora UTC del último respaldo bueno (ver `docs/referencia/estado-respaldo.md`). No es un export: quien lea los exports mira solo el patrón `AAAA-MM-DD.json`.

## Qué cambia en v2 y compatibilidad

- Se agrega `por_canal`. Los campos de v1 (`version`, `fecha`, `total`, `por_estado`) siguen igual de nombre y de tipo.
- Un lector que ignore los campos extra sigue funcionando con v2.
- Un lector que valide `version == 1` exacta **se rompe con v2**. Por eso mady-hub tiene que aceptar v1 y v2 antes de desplegar este cambio.
- Las cotizaciones de antes de la migración (sin origen) cuentan como `directo`.

## Regla de canal

Orden de prioridad (el mismo que usa mady-hub; los casos están en `docs/referencia/canales-ejemplos.json`):

1. gclid presente: `google_ads`.
2. Meta por fuente (`facebook`, `instagram`, `fb`, `ig`, `meta`, `l.facebook.com`, `l.instagram.com`, `m.facebook.com`), aunque el medio sea pago: `meta`.
3. IA por fuente (`chatgpt.com`, `perplexity.ai`, `claude.ai`, etc.): `ia`.
4. Google (`google`, `google.com`) con medio de pago (`cpc`, `ppc`, `paid`, `paidsearch`, `paid_search`): `google_ads`.
5. `organico`: medio `organic`, o buscador (`google`, `bing`, `duckduckgo`, `yahoo`, `ecosia`, `brave`) sin medio de pago.
6. `directo`: fuente vacía, `directo` o `(direct)`.
7. `otro`: lo demás (incluye un anuncio de pago de otro buscador).
