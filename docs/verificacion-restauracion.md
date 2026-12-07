# Prueba de restauración de respaldos

Borrador técnico para ISO 27001 (A.8.13, riesgo R5) y el Issue #231. Una copia que nunca se restauró no es un respaldo comprobado.
El script vive en el repo; **ejecutarlo en el servidor lleva OK del dueño** (DevOps), y la clave privada de `age` nunca va al servidor.

## Comando
```
python -m cotizaciones.infrastructure.verificar_respaldo RESPALDO [--identidad CLAVE_PRIVADA] [--base BASE_VIVA] [--edad-maxima-horas 26]
```
- `RESPALDO`: `madypack-AAAAMMDD-HHMMSS.db` (sin cifrar) o `.db.age` (cifrado; exige `--identidad`).
- Restaura en una carpeta temporal (modo 700) que se borra sola. No escribe en producción ni abre la base viva más que en solo lectura.

Con `respaldar_base --solo-cifrado` (D9) el servidor solo guarda `.db.age`: esta prueba es entonces la forma de restaurar (con `--identidad`, en la máquina del dueño). El `.sha256` que acompaña al `.age` es el del archivo cifrado; el SHA-256 del respaldo en claro lo imprime `respaldar_base` y se compara con `age -d -i CLAVE madypack-….db.age | sha256sum`.

## Qué comprueba
1. Se puede descifrar (si es `.age`) y restaurar con la API de backup de sqlite3.
2. `PRAGMA integrity_check` da `ok`.
3. Existen y se leen las tablas `cotizaciones`, `intentos` y `rechazos`.
4. Informa filas, cotización más reciente, antigüedad (por el nombre del archivo) y columnas que el esquema actual agrega (un respaldo viejo se migra al abrirlo con la app; no es error).
5. Con `--base`: cuántas cotizaciones de la base viva no están en el respaldo.
6. Con `--edad-maxima-horas`: falla si es más viejo (el timer diario es de 03:30; 26 h es el umbral de `ultimo-respaldo.json`).

Sale con 0 si todo está bien y con 1 si no. La salida son conteos y fechas, sin datos personales.

## Cómo se usa como evidencia (04-registro-evidencia)
Quien ejecute la prueba anota fecha, archivo probado (solo el nombre), resultado y las líneas de salida. Frecuencia sugerida: una vez al trimestre y después de cambiar la clave de `age` o el esquema.

## Fuera de alcance de este script
Vaultwarden y el volcado de MySQL (siguen en #231, con el plan de DevOps). La clave privada de `age`: dónde está y que existe una segunda copia lo confirma el dueño.

## Rollback
La prueba no cambia nada: solo borrar la carpeta temporal (lo hace sola).
