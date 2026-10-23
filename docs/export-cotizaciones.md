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

## Comando

    python -m cotizaciones.infrastructure.exportar_cotizaciones [--fecha AAAA-MM-DD]

- Sin `--fecha`, usa el día de hoy en Argentina.
- Lee la base en solo lectura: nunca la crea ni la modifica. Si el archivo de la base no existe, falla.
- Escribe el archivo de forma atómica, con permisos `0600`.
- Variables:
  - `RUTA_BASE_DATOS`: la base SQLite. Default: `datos/madypack.db`.
  - `EXPORT_COTIZACIONES_RUTA`: el archivo de salida. Default: `datos/exportes/cotizaciones-agregado.json`. Está fuera de `frontend/`, así que no se publica.

## Programación

El comando no se programa en este repo. La ejecución diaria la define DevOps, y es un paso aparte del despliegue.
