# Estado del último respaldo (`ultimo-respaldo.json`)

Archivo JSON con la hora UTC de la última copia de la base que terminó bien. Lo lee mady-hub para saber si el respaldo diario está al día. No contiene datos personales, ni nombres de archivos de respaldo, ni rutas, ni contenido de la base.

## Nombre y ubicación

- Nombre exacto: `ultimo-respaldo.json`.
- Carpeta en producción: `/var/lib/madypack-exportes`, la misma carpeta del export diario (`EXPORT_COTIZACIONES_RUTA`). Es un archivo aparte de los `AAAA-MM-DD.json` del export: quien lea el export tiene que mirar solo ese patrón.
- Permisos: `0640`, dueño `madypack`, grupo `madypack-exportes`. La cuenta lectora es `mady-hub`, miembro de ese grupo.

## Esquema (versión 1)

```json
{
  "respaldo_utc": "2026-11-09T06:30:12Z",
  "version": 1
}
```

| Campo | Tipo | Descripción |
|---|---|---|
| `respaldo_utc` | texto `AAAA-MM-DDTHH:MM:SSZ` | Hora UTC en que terminó la última copia buena. El `Z` del final indica UTC. |
| `version` | entero | Versión del esquema. Hoy `1`. Si cambia, cambia este número. |

Las claves se escriben ordenadas.

## Cuándo se actualiza

- Al terminar bien el respaldo diario (`madypack-respaldo.timer`, 03:30, hora de Argentina). El estado se escribe después del respaldo y del cifrado, en `ExecStartPost` de `madypack-respaldo.service`.
- **Si el respaldo o el cifrado fallan, el archivo no se actualiza.** Queda con la hora del último respaldo bueno.
- Escritura atómica: quien lee nunca ve un archivo a medio escribir.

## Qué significa lo que lee mady-hub

- **Archivo con `respaldo_utc` reciente** (menos de 26 horas): el respaldo diario está al día.
- **Archivo viejo** (`respaldo_utc` de hace más de 26 horas): el último respaldo no terminó bien, o el timer no corrió. Es una alerta.
- **Archivo ausente**: nunca se escribió (por ejemplo, antes de instalar la unidad nueva), o alguien lo borró. **No es "respaldo al día"**: se trata como sin dato y se avisa.
- **Versión distinta de 1, JSON inválido o `respaldo_utc` sin el formato de arriba**: sin dato. No se asume nada.

El umbral de 26 horas es una sugerencia que viene del aviso de copias que existía antes; el que lo usa (mady-hub) lo define.

## Por qué no se escribe dentro del programa de respaldo

`ExecStartPost` solo corre si el respaldo sale con código 0. Un fallo del respaldo o del cifrado deja el archivo viejo, que es justo lo que el lector tiene que ver. Escribir el estado dentro de `respaldar_base` obligaría a cuidar ese caso en dos lugares.

## Escritura

La misma que el export diario: temporal propio, grupo `madypack-exportes` (por `EXPORT_COTIZACIONES_GRUPO`), modo `0640` y reemplazo atómico. Si el grupo no existe, el programa sale con 1 y no toca el archivo anterior.
