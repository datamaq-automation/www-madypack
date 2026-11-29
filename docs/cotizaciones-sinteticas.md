# Cotizaciones sintéticas para ensayar el release

Para probar la migración y la retención en staging **sin datos reales ni copia de producción**. El generador
(`backend/src/cotizaciones/infrastructure/datos_sinteticos.py`) crea cotizaciones ficticias:

- Correos en `@ejemplo.test` (dominio reservado), nombres «Persona Ficticia NNNN», teléfonos `+54 11 0000-NNNN`.
- IPs de documentación (`198.51.100.0/24`, `203.0.113.0/24`): una por cotización.
- Combinaciones y cantidades variadas (1 000 a 20 000 bolsas por línea), 1 a 3 líneas por pedido.
- Fechas repartidas hacia atrás en `--meses` (por defecto 18): las de más de 12 meses ya están vencidas para la retención.
- La fuente de precios es de prueba (precio fijo y versión `sintetica;lista=de-prueba`), no una lista real.

## Comandos (los corre DevOps en staging, sobre una base de staging propia y nueva)

1. Crear la base con el esquema **anterior** a `version_precios` y N cotizaciones:

       python -m cotizaciones.infrastructure.datos_sinteticos generar --ruta /var/lib/madypack-staging/sintetico.db \
           --n 300 --meses 18 --semilla 1 --esquema-previo

2. Verificar la migración con el código nuevo: la columna `version_precios` aparece, las filas viejas quedan con `''`
   y M cotizaciones nuevas guardan la versión de prueba:

       python -m cotizaciones.infrastructure.datos_sinteticos verificar --ruta /var/lib/madypack-staging/sintetico.db \
           --con-version 5

Salida esperada del paso 2: `columna version_precios presente: True`, `sin versión (filas viejas): 300`,
`con versión de prueba: 5`.

## Reglas

- `generar` no sobrescribe una base existente: usar una ruta nueva.
- La base de staging es propia (no la de producción). No se copian datos reales.
- Los comandos no tocan el servidor de producción ni el vhost.
