# Importador de producción: planillas a MySQL (diseño)

Glosario de costo, margen y precio: [margenes-glosario-y-flujo.md](margenes-glosario-y-flujo.md) (las definiciones viven allá).

Estado: diseño (29/11/2026). Issue #312, épica #307. No contiene datos: los libros reales son confidenciales, no van a git
y el ensayo se hace solo en local. Este documento no cita nombres de personas ni valores de la planilla.

## 1. Qué alimenta

| Dato | Para qué | Destino |
|---|---|---|
| Producción mensual (bolsas buenas por mes) | Capacidad normal: promedio móvil de 12 meses | `PoliticaDeCapacidadNormal` |
| Merma por tirada (kilos buenos y malos) | Calidad Q del costo de papel | Costo de papel |
| Peso por bolsa y superficie | Consumo teórico de papel | Costo de papel |
| Kilos de papel y valor del kilo | Costo real de papel | Precio del kilo (MySQL) |
| Manijas (consumo por orden) | Costo de cuerdas y manijas | `CuerdasYManijas` |
| Descartes | Merma de arranque y de cambio de formato | Merma por etapa |

Lo que Xubio sí puede guardar (depósitos, stock, compras) va a la réplica, no aquí (decisión del dueño).

## 2. Puerto y adaptador de lectura

- Puerto `LectorDeProduccion` (dominio): entrega registros normalizados por período, sin campos personales.
- Adaptadores: `LectorPlanillaLocal` (lee un archivo fuera del repo, con permisos 0600 como los parámetros de costos) y
  `LectorFixture` (datos sintéticos, para pruebas en el repo).
- Un registro de producción: período (AAAA-MM), código de tirada, medida, papel, cantidad buena, cantidad mala, kilos.
  Sin legajo, sin nombre, sin datos de cliente.

## 3. Esquema MySQL (migración versionada, solo esquema)

Tablas (nombres provisorios, una migración `0002_produccion.sql`):
- `produccion_mensual(periodo, bolsas_buenas, fuente, version_importacion)`: clave (periodo, fuente).
- `tirada(id_tirada, fecha, medida, papel, cantidad_buena, cantidad_mala, kilos_papel, kilos_buenos, kilos_malos)`.
- `importacion(version, fecha, huella_archivo, conteos)`: historial de cada carga (quién y cuándo, sin datos).

Historial: cada importación nueva crea una versión; las filas nunca se borran, se reemplazan por versión. La vigencia de
un valor (p. ej., el precio del kilo) sigue el mismo modelo que `RepositorioDeValores`.

## 4. Importador idempotente con informe de calidad

- Entrada: el archivo (o los archivos) fuera del repo. Salida: filas en las tablas y un informe **solo con conteos**
  (filas leídas, aceptadas, rechazadas por motivo genérico, meses cubiertos).
- Idempotente: la huella del archivo (sha256) identifica la importación; volver a correr el mismo archivo no duplica nada.
- Rechazos por motivo, nunca por valor (sin mostrar filas con datos).
- Descartes: se importan como conteo por tirada, sin nombre de quien registró.

## 5. Cómo alimenta el costeo

- **Capacidad normal:** `PoliticaDeCapacidadNormal` (promedio móvil de 12 meses) lee `produccion_mensual`. Si falta un
  mes de la ventana, no hay capacidad (pendiente).
- **Merma por tirada:** calidad Q por tramo de cantidad, calculada desde `tirada` (kilos buenos sobre kilos totales).
- **Peso por bolsa:** geometría (ya existe) más el gramaje del papel; el peso real se usa solo para verificar.

## 6. Riesgos y límites

- Datos confidenciales: sin git, sin fixtures reales, ensayo local, backups fuera del repo.
- Calidad de la fuente: los agregados de la planilla tienen pocas órdenes en tramos chicos (n = 2 bajo 5 000 bolsas):
  los tramos sin muestra quedan pendientes.
- Mismo formato en distintos años: el importador valida encabezados y rechaza el archivo entero si cambian.

## 7. Pendientes del dueño

- Confirmar la base de destino (MySQL de www-madypack) y el orden de migración de los libros.
- Decidir si el histórico de clientes entra en el importador (fuera de producción, no se necesita para el costeo).
