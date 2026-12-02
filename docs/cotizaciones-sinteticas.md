# Cotizaciones sintéticas para ensayar el release

Para probar la migración y la retención en staging **sin datos reales ni copia de producción**. El generador
(`backend/tools/datos_sinteticos.py`; la ruta `cotizaciones.infrastructure.datos_sinteticos` queda deprecada por una versión) crea cotizaciones ficticias:

- Correos en `@ejemplo.test` (dominio reservado), nombres «Persona Ficticia NNNN», teléfonos `+54 11 0000-NNNN`.
- IPs de documentación (`198.51.100.0/24`, `203.0.113.0/24`): una por cotización.
- Combinaciones y cantidades variadas (1 000 a 20 000 bolsas por línea), 1 a 3 líneas por pedido.
- Fechas repartidas hacia atrás en `--meses` (por defecto 18): las de más de 12 meses ya están vencidas para la retención.
- La fuente de precios es de prueba (precio fijo y versión `sintetica;lista=de-prueba`), no una lista real.

## Comandos (los corre DevOps en staging, sobre una base sintética aparte, nunca sobre madypack.db)

Raíz real de staging (verificada en `deploy/LEEME.md`): `/opt/apache/staging-madypack`, con `current/` (enlace al
release), `venv/` y la base en `/var/lib/madypack-staging/` (`madypack.db` y respaldos). Los comandos se corren como
el usuario `madypack-staging`, desde `current/backend`, con el venv de staging y `PYTHONPATH=src` (mismo patrón que el
respaldo de DevOps).

1. Crear la base sintética, con el esquema **anterior** a `version_precios` y N cotizaciones:

       cd /opt/apache/staging-madypack/current/backend
       PYTHONPATH=src /opt/apache/staging-madypack/venv/bin/python -m tools.datos_sinteticos \
           generar --ruta /var/lib/madypack-staging/sintetico.db --n 300 --meses 18 --semilla 1 --esquema-previo

2. Verificar la migración con el código nuevo (la misma base sintética, con el release nuevo activo):

       cd /opt/apache/staging-madypack/current/backend
       PYTHONPATH=src /opt/apache/staging-madypack/venv/bin/python -m tools.datos_sinteticos \
           verificar --ruta /var/lib/madypack-staging/sintetico.db --con-version 5

Salida esperada del paso 2: `columna version_precios presente: True`, `sin versión (filas viejas): 300`,
`con versión de prueba: 5`.

## Reglas

- `generar` no sobrescribe una base existente: usar una ruta nueva.
- La base sintética es aparte: `madypack.db` de staging no se toca. No se copian datos reales.
- Los comandos no tocan el servidor de producción ni el vhost.
- El generador viaja en el paquete de release (`git archive`) porque DevOps lo corre en staging desde `current/backend`.
  Sacarlo del paquete de producción (con `export-ignore` o trasladándolo a otro lugar) cambia ese procedimiento: es una
  decisión del dueño, no se hace en el código.
