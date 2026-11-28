# Informe de evidencia técnica

Borrador técnico para ISO 27001 (cláusulas 9.1 y 9.2, A.8.8; opción A, alinearse sin certificar). Alimenta el registro de evidencia del SGSI (`docs/seguridad/04-registro-evidencia-vps.md` del repo padre) con lo que se puede medir desde este repo, de forma repetible y solo de lectura.

## Comando
```
python -m cotizaciones.infrastructure.informe_evidencia [--db BASE] [--estado-respaldo ultimo-respaldo.json] [--plazo-meses 12] [--auditar] [--salida informe.md]
```
Sin opciones mide solo el repo, sin leer el `.env`. `--db` y `--estado-respaldo` se usan en el servidor (con OK del dueño; son lecturas). `--auditar` corre `pip-audit` si está instalado y consulta la red.

## Qué incluye
1. Versión: commit, rama y si el árbol está limpio.
2. Dependencias: huella SHA-256 de los archivos de requisitos y, con `--auditar`, vulnerabilidades conocidas.
3. Cabeceras de seguridad que declara la plantilla del vhost de producción (presencia). Es la plantilla, no lo que sirve el servidor.
4. Con `--db`: permisos de la base (600) y de su carpeta (700), y la simulación de retención (solo conteos).
5. Con `--estado-respaldo`: antigüedad del último respaldo (al día hasta 26 h).

## Qué no incluye
- El resultado de `./scripts/ci.sh`: se reporta en cada PR.
- Datos personales, secretos, rutas de respaldos ni valores de configuración.
- El estado del VPS (firewall, sudoers, llaves): lo mide DevOps.

## Uso como evidencia
Guardar el informe fechado fuera del repo (contiene commit y huellas, no secretos) y citarlo en el registro de evidencia. Frecuencia sugerida: mensual y antes de cada release.
