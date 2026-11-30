# Inventario de responsabilidades de www-madypack

Estado: 30/11/2026. Sin datos reales: solo qué hace cada parte, dónde guarda sus datos y cómo se clasifica.
Regla vigente: **Xubio es la única fuente de verdad y no se duplica** (compras, ventas, clientes, productos, listas,
stock, facturación y costos de insumos desde las facturas de compra). Congelamiento: no se agregan funciones nuevas
sobre esos temas hasta tener `docs/COBERTURA-XUBIO-COSTOS.md` (xubio-replica) — **todavía no está en el repo**, por
eso la columna de cobertura de Xubio es provisoria y se basa en el swagger oficial y en las decisiones del dueño.

Clasificación:
- **propio, Xubio no lo tiene**: se queda en www-madypack.
- **duplicado, migrar a Xubio**: se retira cuando Xubio sea la fuente (plan en la última sección).
- **consumo de Xubio por puerto**: se lee de Xubio a través de un puerto; no se guarda copia propia.
- **dudoso**: no está claro; se decide con el dueño antes de tocarlo.

Tamaños: líneas de código fuente del módulo (no de pruebas). Totales en `backend/src`: 6 519 líneas en cotizaciones,
3 602 en presupuestador, 393 en composición, 222 en remuneraciones, 193 en catálogo; 72 archivos de frontend.

## 1. Cotizaciones (sitio público y formulario)

| Módulo | Qué hace | Dato y dónde | Xubio | Clasificación | Líneas |
|---|---|---|---|---|---|
| `cotizaciones/domain/cotizacion.py` | Validación del formulario | No guarda | No aplica | propio | 191 |
| `cotizaciones/application/registrar_cotizacion.py` | Caso de uso: antispam, límite por IP, verificación, guardado y envío | SQLite (cotizaciones) | Cliente y presupuesto van a Xubio al aceptar | propio (captura); la copia a Xubio, ver puertos | 354 |
| `cotizaciones/adapters/persistencia/sqlite.py`, `esquema.py`, `utiles.py` | Repositorio de cotizaciones | SQLite | — | propio | 326 + 87 + 213 |
| `cotizaciones/adapters/api/*` | Rutas HTTP, endurecimiento, IP del cliente | No guarda | — | propio | 198 + 137 + 83 |
| `cotizaciones/adapters/verificacion/turnstile.py`, `adapters/resenas/google_places.py` | Verificación humana y reseñas | Externo | — | propio | 81 + 159 |
| `cotizaciones/infrastructure/*` (app, config, respaldo, purga, export, estado comercial, verificación de respaldo) | Operación del servicio | Archivos de respaldo y export | — | propio (operación) | ~2 654 en total |
| `cotizaciones/infrastructure/informe_evidencia.py`, `datos_sinteticos.py` | Informe y datos de prueba | Sin datos reales | — | dudoso (¿hace falta en producción?) | 212 + 210 |
| `frontend/` | Sitio público estático | Ninguno | — | propio | 72 archivos |

## 2. Bandeja de salida y puertos hacia Xubio

| Módulo | Qué hace | Dato y dónde | Xubio | Clasificación | Líneas |
|---|---|---|---|---|---|
| `cotizaciones/domain/bandeja_salida.py` | Encola y reintenta envíos a Xubio (idempotente) | Memoria (adaptador) / SQLite | Xubio recibe el presupuesto | consumo de Xubio por puerto | 126 |
| `cotizaciones/application/puertos.py` | Puertos: repositorio, correo, reloj, fuente de precios | — | — | propio (contrato) | 122 |
| `cotizaciones/adapters/xubio/clientes_presupuestos_memoria.py` | `ClientesPort` y `PresupuestosPort` en memoria | Memoria | Clientes y presupuestos son de Xubio | consumo de Xubio por puerto (sin cablear) | 47 |
| `cotizaciones/adapters/precios/cliente_xubio_oficial.py`, `precios_xubio.py` | Lee listas de precios de Xubio | Ninguno propio | Listas de precios de Xubio | consumo de Xubio por puerto | 87 + 120 |
| `presupuestador/costeo/adaptadores/gastos_xubio.py` | Traduce asientos contables de Xubio a renglones de gasto | Ninguno propio | Asientos de Xubio | consumo de Xubio por puerto (cliente HTTP pendiente de endpoint, #149) | 135 |

## 3. Costeo (costos, márgenes, capacidad, rutas, producción)

| Módulo | Qué hace | Dato y dónde | Xubio | Clasificación | Líneas |
|---|---|---|---|---|---|
| `presupuestador/costeo/dominio/valores/vigencia.py` + `adaptadores/repositorio_valores_sql.py`, `repositorio_valores_memoria.py` | Valores con historial y vigencia (margen, piso, techo, costos) | MySQL (tabla `valores_costeo`) / memoria | Margen y piso: no los tiene Xubio. Insumos: sí (facturas) | propio para margen y rutas; insumos, ver fila de insumos | 81 + 102 + 52 |
| `presupuestador/costeo/adaptadores/config_mysql.py`, `verificar_mysql.py` | Conexión y verificación de MySQL | Credenciales (archivo 0600) | — | propio (infraestructura) | 113 + 89 |
| `presupuestador/costeo/adaptadores/parametros_json.py`, `parametros_yaml.py`, `parametros_combinacion_json.py` | Parámetros de costo desde archivos fuera del repo | Archivo 0600 | Insumos: sí | **duplicado, migrar a Xubio cuando haya acceso** (precios de papel y pegamento son provisorios; ver `docs/parametros-costos.md`) | 118 + 74 + 54 |
| `presupuestador/costeo/dominio/costos_fijos/grupos.py`, `fuente_de_gastos.py` | Agrupa gastos fijos por grupo y centro | Gastos desde Xubio (asientos) | Gastos: sí | consumo de Xubio por puerto; la agrupación es propia | 123 + 66 |
| `presupuestador/costeo/dominio/sistemas/sistemas.py` | Sistema de costo (completo normalizado integral y variable) | Ninguno | — | propio, Xubio no lo tiene | 130 |
| `presupuestador/costeo/dominio/capacidad/*`, `dominio/produccion/rutas.py`, `adaptadores/repositorio_rutas.py`, `aplicacion/ruta_de_combinacion.py` | Capacidad normal, rutas por etapa, ruta por defecto | Valores con vigencia | — | propio, Xubio no lo tiene (rutas son de producción) | 23 + 60 + 75 + 54 |
| `presupuestador/costeo/adaptadores/produccion_csv.py`, `tiradas_csv.py`, `importador_produccion_sql.py` | Importa producción y tiradas de las planillas | MySQL (`produccion_mensual`, `tirada`, `importacion`) | Stock y depósitos: sí (réplica), producción: dudoso | dudoso (ver sección 6) | 64 + 75 + 97 |
| `presupuestador/costeo/dominio/variantes/costo_por_variante.py` | Costo por variante (manijas e impresión) | Ninguno | — | propio | 31 |

## 4. Precios, márgenes y listas

| Módulo | Qué hace | Dato y dónde | Xubio | Clasificación | Líneas |
|---|---|---|---|---|---|
| `presupuestador/precios/dominio/indicadores.py` | Margen de contribución y de ganancia | Ninguno | — | propio, Xubio no lo tiene | 70 |
| `presupuestador/precios/dominio/margen.py`, `pedido_minimo.py`, `variable_competencia.py` | Políticas de margen, pedido mínimo y competencia | Valores con vigencia | — | propio | 141 + 132 + 35 |
| `presupuestador/precios/dominio/referencias.py` | Bandas de referencia de competidores | Observaciones (manual o externas) | — | propio (la lista de competidores la fija el dueño) | 90 |
| `presupuestador/precios/dominio/correspondencia_sku.py`, `gramaje_fijado.py`, `skus_stock.py`, `sku.py` | Código SKU propio, gramaje y tabla de stock | Código en el repo (datos de producto, no de stock) | Códigos de producto: Xubio es la fuente | **duplicado, migrar a Xubio** (el código de producto lo define el catálogo de Xubio) | 47 + 60 + 37 + 54 |
| `presupuestador/precios/dominio/intercambio.py`, `precios/aplicacion/lista_intercambio.py`, `composicion/lista_intercambio.py` | Genera la lista de precios v2 que se carga en Xubio | Archivo de salida | La lista de precios es de Xubio | **duplicado, migrar a Xubio** | 132 + 66 + 78 |
| `composicion/costo_sku.py`, `composicion/fuentes_precios.py` | Costo y precio por SKU; fuentes de precios | Ninguno | — | propio (el costo de insumos sale de los parámetros, provisorio) | 124 + 167 |
| `catalogo/opciones.py`, `catalogo/formato.py` | Medidas, papeles, manijas y logos del sitio | Código | El catálogo de productos es de Xubio | dudoso: el listado público es propio; el maestro de productos es de Xubio | 37 + 79 |

## 5. Remuneraciones

| Módulo | Qué hace | Dato y dónde | Xubio | Clasificación | Líneas |
|---|---|---|---|---|---|
| `remuneraciones/dominio/escala.py`, `politicas.py` | Escala salarial y políticas de costo laboral | Valores (a cargar) | No sé si Xubio liquida sueldos | dudoso (confirmar con el dueño si la nómina entra en Xubio) | 66 + 105 |

## 6. Dudosos que hay que decidir con el dueño

- **Producción mensual y tiradas**: ¿la producción la lleva Xubio (depósitos, stock) o queda en la planilla propia?
- **Escala salarial**: ¿la nómina está en Xubio?
- **Informe de evidencia y datos sintéticos**: ¿se usan en producción o solo en pruebas?
- **Maestro de productos del sitio**: el catálogo público es propio; el maestro de productos es de Xubio.

## 7. Plan de adelgazamiento (sin mover ni borrar nada todavía)

Orden, un PR por paso, con rollback en cada uno:

1. **Insumos (papel y pegamento):** parámetros provisorios → puerto de lectura de costo de Xubio (facturas de compra),
   con el mapa insumo → código de producto de Xubio. El mapa lo define el catálogo de Xubio del dueño; no se inventa.
   Rollback: volver a leer el archivo de parámetros (se conserva hasta el paso final).
2. **Códigos y listas:** la lista v2 y la tabla SKU pasan a leerse del catálogo de Xubio. Rollback: generar la lista
   desde la tabla local.
3. **Clientes y presupuestos:** cablear `ClientesPort` y `PresupuestosPort` a Xubio (ya tienen adaptador en memoria).
   Rollback: la bandeja de salida sigue guardando local hasta confirmar.
4. **Retiro de parámetros propios de insumos:** solo después de 1 y 2 en producción. Rollback: restaurar el archivo.
5. **Congelar** lo que queda propio y no crece: rutas, capacidad, margen y su política, tarifa de dos partes, competencia.

Lo que **no** se borra sin decisión del dueño: cotizaciones (datos personales), respaldos, y los dudosos de la sección 6.

Pendientes para este inventario: `docs/COBERTURA-XUBIO-COSTOS.md` (xubio-replica) para confirmar la columna de Xubio.
