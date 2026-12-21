# Inventario de responsabilidades de www-madypack

Glosario de costo, margen y precio: [margenes-glosario-y-flujo.md](margenes-glosario-y-flujo.md) (las definiciones viven allá).

Estado: 30/11/2026. Sin datos reales: qué hace cada parte, dónde guarda sus datos y cómo se clasifica.
Regla vigente: **Xubio es la única fuente de verdad y no se duplica**.

Clasificación:
- **propio, Xubio no lo tiene**: se queda en www-madypack.
- **duplicado, migrar a Xubio**: se retira cuando Xubio sea la fuente (plan en la sección 7).
- **consumo de Xubio por puerto**: se lee de Xubio por un puerto; no se guarda copia propia.
- **dudoso**: se decide con opciones y recomendación (sección 6).

Tamaños: líneas de código fuente (sin pruebas). Totales en `backend/src`: 6 519 líneas en cotizaciones, 3 602 en
presupuestador, 393 en composición, 222 en remuneraciones, 193 en catálogo; 72 archivos de frontend.

## 0. Cobertura de Xubio

Según `docs/COBERTURA-XUBIO-COSTOS.md` (xubio-replica, PR #244, rama develop):

- **Sí tiene:** comprobantes de compra con sus ítems (producto, cantidad, precio, importe, IVA, centro de costo,
  depósito); comprobantes y presupuestos de venta; clientes; listas de precios; productos; saldos de stock sin valuar;
  ajustes de stock sin costo; cuentas, centros de costo y asientos contables.
- **Un solo dato de costo por producto:** `precioUltCompra` (último precio, sin fecha ni cantidad).
- **No tiene:** valuación o costo de stock, movimientos de stock, órdenes de producción, recetas (BOM), mano de obra,
  informes contables (balance, libro diario, mayor), ni costo, rentabilidad o margen.

Congelamiento vigente: no se agregan funciones nuevas sobre compras, proveedores, clientes, productos, listas, stock,
facturación o costos de insumos hasta que el dueño levante la postergación del acceso a Xubio real.

Paso 5 del plan (sección 7), congelado: rutas, capacidad, margen y su política, tarifa de dos partes y competencia
(`backend/src/domain/costeo/services.py` (capacidad y rutas), `backend/src/domain/costeo/value_objects.py` (rutas y tiradas),
`backend/src/presupuestador/costeo/adapters/repositorio_rutas.py`, `backend/src/presupuestador/costeo/application/ruta_de_combinacion.py`,
`backend/src/domain/precios/indicadores.py`, `backend/src/domain/precios/margen.py`, `backend/src/domain/precios/pedido_minimo.py`,
`backend/src/domain/precios/variable_competencia.py`). No se agregan funciones nuevas: solo correcciones de errores y
mantenimiento. No cambia ningún valor de precio, margen ni tarifa. Rollback: revertir este cambio de documentación.

## 1. Cotizaciones (sitio público y formulario)

| Módulo | Qué hace | Dato y dónde | Xubio | Clasificación | Líneas |
|---|---|---|---|---|---|
| `domain/cotizaciones/cotizacion.py` | Validación del formulario | No guarda | No aplica | propio | 191 |
| `application/cotizaciones/registrar_cotizacion.py` | Caso de uso: antispam, límite por IP, verificación, guardado y envío | SQLite (cotizaciones) | Cliente y presupuesto van a Xubio al aceptar | propio (captura); copia a Xubio, ver sección 2 | 354 |
| `adapters/cotizaciones/persistencia/sqlite.py`, `esquema.py`, `utiles.py` | Repositorio de cotizaciones | SQLite | — | propio | 326 + 87 + 213 |
| `adapters/cotizaciones/api/*` | Rutas HTTP, endurecimiento, IP del cliente | No guarda | — | propio | 198 + 137 + 83 |
| `adapters/cotizaciones/verificacion/turnstile.py`, `adapters/resenas/google_places.py` | Verificación humana y reseñas | Externo | — | propio | 81 + 159 |
| `infrastructure/fastapi/`, `infrastructure/settings/` y `infrastructure/operacion/*` (app, config, respaldo, purga, export, estado comercial, verificación de respaldo) | Operación del servicio | Archivos de respaldo y export | — | propio (operación) | ~2 654 en total |
| `backend/tools/informe_evidencia.py`, `backend/tools/datos_sinteticos.py` | Informe de evidencia y datos de prueba: herramientas bajo demanda, fuera del producto (#382) | Sin datos reales | — | propio (herramienta; 6.3 opción B, hecho) | 226 + 210 |
| `frontend/` | Sitio público estático | Ninguno | — | propio | 72 archivos |

## 2. Bandeja de salida y puertos hacia Xubio

| Módulo | Qué hace | Dato y dónde | Xubio | Clasificación | Líneas |
|---|---|---|---|---|---|
| `domain/cotizaciones/bandeja_salida.py` | Encola y reintenta envíos a Xubio (idempotente) | Memoria / SQLite | Xubio recibe el presupuesto | consumo de Xubio por puerto | 126 |
| `application/cotizaciones/puertos.py` | Puertos: repositorio, correo, reloj, fuente de precios | — | — | propio (contrato) | 122 |
| `adapters/cotizaciones/xubio/clientes_presupuestos_memoria.py` | `ClientesPort` y `PresupuestosPort` en memoria | Memoria | Clientes y presupuestos son de Xubio | consumo de Xubio por puerto (sin cablear) | 47 |
| `adapters/cotizaciones/precios/cliente_xubio_oficial.py`, `precios_xubio.py` | Lee listas de precios de Xubio | Ninguno propio | Listas de precios de Xubio | consumo de Xubio por puerto | 87 + 120 |
| `presupuestador/costeo/adapters/gastos_xubio.py` | Traduce asientos contables de Xubio a renglones de gasto | Ninguno propio | Asientos contables: sí (lectura) | consumo de Xubio por puerto (cliente HTTP pendiente de endpoint, #149) | 135 |

## 3. Costeo (costos, márgenes, capacidad, rutas, producción)

| Módulo | Qué hace | Dato y dónde | Xubio | Clasificación | Líneas |
|---|---|---|---|---|---|
| `presupuestador/costeo/dominio/valores/vigencia.py` + `adaptadores/repositorio_valores_sql.py`, `repositorio_valores_memoria.py` | Valores con historial y vigencia (margen, piso, techo, costos) | MySQL (`valores_costeo`) / memoria | Margen y piso: no. Insumos: sí (detalle de compras) | propio para margen y rutas; insumos, ver fila siguiente | 81 + 102 + 52 |
| `presupuestador/costeo/adapters/config_mysql.py`, `verificar_mysql.py` | Conexión y verificación de MySQL | Credenciales (archivo 0600) | — | propio (infraestructura) | 113 + 89 |
| `presupuestador/costeo/adapters/parametros_json.py`, `parametros_yaml.py`, `parametros_combinacion_json.py` | Parámetros de costo desde archivos fuera del repo | Archivo 0600 | Sí: detalle de compras con ítems; `precioUltCompra` solo como último precio | **duplicado, migrar a Xubio cuando haya acceso** (papel y pegamento provisorios; ver `docs/referencia/parametros-costos.md`) | 118 + 74 + 54 |
| `presupuestador/costeo/dominio/costos_fijos/grupos.py`, `fuente_de_gastos.py` | Agrupa gastos fijos por grupo y centro | Gastos desde Xubio (asientos) | Asientos: sí (lectura); informes contables: no | consumo de Xubio por puerto; la agrupación es propia | 123 + 66 |
| `presupuestador/costeo/dominio/sistemas/sistemas.py` | Sistema de costo (completo normalizado integral y variable) | Ninguno | — | propio, Xubio no lo tiene | 130 |
| `presupuestador/costeo/dominio/capacidad/*`, `dominio/produccion/rutas.py`, `adaptadores/repositorio_rutas.py`, `aplicacion/ruta_de_combinacion.py` | Capacidad normal, rutas por etapa, ruta por defecto | Valores con vigencia | — | propio, Xubio no lo tiene | 23 + 60 + 75 + 54 |
| `presupuestador/costeo/adapters/produccion_csv.py`, `tiradas_csv.py`, `importador_produccion_sql.py` | Importa producción y tiradas de las planillas | MySQL (`produccion_mensual`, `tirada`, `importacion`) | No tiene producción | propio (ver 6.1) | 64 + 75 + 97 |
| `presupuestador/costeo/dominio/variantes/costo_por_variante.py` | Costo por variante (manijas e impresión) | Ninguno | — | propio | 31 |

## 4. Precios, márgenes y listas

| Módulo | Qué hace | Dato y dónde | Xubio | Clasificación | Líneas |
|---|---|---|---|---|---|
| `presupuestador/precios/dominio/indicadores.py` | Margen de contribución y de ganancia | Ninguno | — | propio, Xubio no lo tiene | 70 |
| `backend/src/domain/precios/margen.py`, `backend/src/domain/precios/pedido_minimo.py`, `backend/src/domain/precios/variable_competencia.py` | Políticas de margen, pedido mínimo y competencia | Valores con vigencia | — | propio | 141 + 132 + 35 |
| `presupuestador/precios/dominio/referencias.py` | Bandas de referencia de competidores | Observaciones (manual o externas) | — | propio (la lista de competidores la fija el dueño) | 90 |
| `presupuestador/precios/dominio/correspondencia_sku.py`, `gramaje_fijado.py`, `skus_stock.py`, `sku.py` | Código SKU propio, gramaje y tabla de stock | Código en el repo (datos de producto, no de stock) | `ProductoVentaBean.codigo` es la fuente del código | **partido** (ver 6.4): el código se lee de Xubio; los atributos técnicos quedan propios | 47 + 60 + 37 + 54 |
| `presupuestador/precios/dominio/intercambio.py`, `precios/aplicacion/lista_intercambio.py`, `composicion/lista_intercambio.py` | Genera la lista de precios v2 que se carga en Xubio | Archivo de salida | La lista de precios es de Xubio | **duplicado, migrar a Xubio** | 132 + 66 + 78 |
| `composicion/costo_sku.py`, `composicion/fuentes_precios.py` | Costo y precio por SKU; fuentes de precios | Ninguno | — | propio (el costo de insumos sale de parámetros provisorios) | 124 + 167 |
| `domain/catalogo/value_objects.py`, `domain/catalogo/services.py` | Medidas, papeles, manijas y logos del sitio | Código | Xubio tiene código, nombre, unidad, categoría, IVA y estado | partido (6.4): atributos técnicos propios; código y nombre de Xubio | 37 + 79 |

## 5. Remuneraciones

| Módulo | Qué hace | Dato y dónde | Xubio | Clasificación | Líneas |
|---|---|---|---|---|---|
| `domain/remuneraciones/value_objects.py`, `repositories.py`, `services.py` | Escala salarial y políticas de costo laboral | Valores (a cargar) | Xubio no tiene nómina ni sueldos | propio (6.2) | 66 + 105 |

## 6. Dudosos: opciones y recomendación

Regla aplicada: propio si Xubio no lo cubre. Certezas del swagger oficial fijado (63 rutas): Xubio **no tiene**
órdenes de producción, recetas ni lotes; **no tiene** empleados, nómina ni sueldos; **sí tiene** `ProductoVentaBean`
(codigo, usrcode, nombre, unidadMedida, categoria, tasaIva, precioUltCompra, activo).

### 6.1 Producción mensual y tiradas — PROPIO (certeza)

| Opción | Ventajas | Desventajas |
|---|---|---|
| A. Propio en www-madypack (planilla importada a MySQL: `produccion_mensual`, `tirada`) | Xubio no tiene producción; ya está hecho (#337 a #339) | Un dato más fuera de Xubio |
| B. Cargar producción como ajustes de stock en Xubio | Centraliza depósitos | `ajusteStockBean` no tiene costo; no reemplaza tiradas ni mermas |
| C. Dejar la planilla como fuente externa, sin importar | Sin código que mantener | Pierde la capacidad normal y la calidad por tirada del costeo |

**Recomendada: A.** Integración futura posible, solo documentada: la tirada terminada podría reflejarse en Xubio como
par de ajustes de stock (baja de papel, alta de bolsas) por la bandeja de salida, cuando haya acceso real.

### 6.2 Escala salarial (mano de obra) — PROPIO (certeza)

| Opción | Ventajas | Desventajas |
|---|---|---|
| A. Propio (escala FGB, convenio y política salarial en www-madypack) | Xubio no tiene nómina ni sueldos | Hay que mantener la escala a mano |
| B. Leer sueldos como asientos contables de Xubio | Una sola fuente de costo si el contador los registra | Sin horas ni convenio; depende de cómo cargue el contador |
| C. Eliminar el módulo | Menos código | Pierde el costo de mano de obra del costo completo |

**Recomendada: A.** El costo real de mano de obra, cuando se use, entra por los asientos por centro de costo (B como
fuente de costo real, no como escala).

### 6.3 Informe de evidencia y datos sintéticos — DUDA TÉCNICA (no es tema de Xubio)

| Opción | Ventajas | Desventajas |
|---|---|---|
| A. Mantener dentro del producto, fuera del camino público | Sin cambios | Datos de prueba y código de auditoría en el producto |
| B. Datos sintéticos solo en tests y fixtures; el informe de evidencia como script que lee datos reales y se ejecuta bajo demanda | El producto queda limpio; la evidencia sigue disponible | Cambia dónde corre el informe (PR aparte) |
| C. Borrar | Menos código | Pierde la evidencia de auditoría (ISO 27001) |

**Recomendada: B.** Los datos sintéticos nunca viven en el producto. El cambio de ubicación del informe se hace en un
PR aparte, cuando tenga riesgo bajo; este documento no lo ejecuta.

### 6.4 Maestro de productos — PARTIDO (certeza)

| Parte | Dónde vive | Motivo |
|---|---|---|
| Código (el SKU propio con gramaje), nombre, unidad, categoría, IVA y estado | **Xubio** (`ProductoVentaBean`) | Xubio ya los tiene: fuente única |
| Atributos técnicos: papel, medidas, gramaje, manijas, impresión, ruta, descartable asociado | **www-madypack** (propio) | Xubio no los tiene |
| Vínculo | El **código** | No se duplican nombre ni precio |

**Recomendada: partido.** El espejo local de nombres y precios (tabla de correspondencia) se congela; el código queda
como clave. Cuando haya acceso real, el código se lee de Xubio por puerto.

## 6b. Decisiones que quedan para el dueño

- Cuándo se levanta la postergación del acceso real a Xubio (plan de la sección 7).
- Si el contador registra sueldos en Xubio para usarlos como conciliación del costo laboral (sección 6.2).

## 7. Plan de adelgazamiento (sin mover ni borrar nada todavía)

Dependencia de acceso real a Xubio (postergado por el dueño): **sí** = requiere leer o escribir en Xubio real;
**no** = se puede hacer ya, sin él.

1. **Insumos (papel y pegamento)** — *depende del acceso real: sí*. Puerto de lectura de compras con ítems
   (`comprobanteCompraBean.transaccionProductoItems`), con el mapa insumo → código de producto de Xubio, que define el
   catálogo de Xubio del dueño; no se inventa. Rollback: volver a leer el archivo de parámetros (se conserva hasta el paso 4).
2. **Códigos y listas** — *depende del acceso real: sí*. La lista v2 y la tabla SKU se leen del catálogo de Xubio.
   Rollback: generar la lista desde la tabla local.
3. **Clientes y presupuestos** — *depende del acceso real: sí*. Cablear `ClientesPort` y `PresupuestosPort` a Xubio
   (ya tienen adaptador en memoria). Rollback: la bandeja sigue guardando local hasta confirmar.
4. **Retiro de parámetros propios de insumos** — *depende del acceso real: sí, y solo después de 1 y 2 en producción*.
   Rollback: restaurar el archivo.
5. **Congelar** lo propio que no crece: rutas, capacidad, margen y su política, tarifa de dos partes, competencia —
   *depende del acceso real: no*.

Lo que **no** se borra sin decisión del dueño: cotizaciones (datos personales), respaldos y los dudosos de la sección 6.

Lo que se puede hacer **ya, sin acceso a Xubio**: documentar (este inventario), mantener los parámetros marcados como
provisorios, definir la interfaz de los puertos con adaptadores en memoria, y congelar lo propio (paso 5).

## 8. Forma del motor (decisión del dueño)

El motor de costos y precios vive en www-madypack como contexto aislado, sin servicio aparte. Sus fronteras con Xubio
son puertos: lo que Xubio cubre se consume por puerto (y se migra según la sección 7), y lo que no cubre se queda en el
motor. Este inventario no cambia por esta decisión: la clasificación de cada módulo sigue vigente.

## 9. Estado al 30/11/2026 (lo hecho hoy)

- Retirado: generador legacy de lista v1 (`generar_lista_precios.py`, −124 líneas con sus pruebas, #400) y la ruta v1
  de intercambio (`CODIGOS_V1` y `version=1`, #401; −43 y +25 líneas). La lista de intercambio es solo v2.
- Lectura de precios por SKU propio (#398); la correspondencia guarda el SKU de cada combinación.
- Adaptadores de lectura y escritura (detrás de flag o sin cablear): productos (#390), stock (#391), clientes (#388),
  listas (#386), costo de compras simulado (#392), presupuestos detrás de la flag (#402).
- Piso de contribución conectado a la fórmula de precio (#403).
- Qué falta de acceso real a Xubio: confirmar los endpoints y los campos con la API real (#149); cargar los IDs reales de
  los maestros (dueño, #150 y #254); el cableado de presupuestos al flujo (#255 y #291); el mapa insumo → código (#373).
- Medición (30/11): borrado de `cotizacion/envio.js` (#409, sin uso; el plan de migración lo recrea en su PR 4).
  `generate_lead` suma `form_name`, `cantidad_items` y `tiene_precio`; `form_submit_attempt` y `generate_lead_error`
  van solo a GA4 y dataLayer (#410). Guía: `docs/referencia/medicion-gtm.md`.
- Retención (30/11): pruebas de la purga de la base con la API actual: vencidas, IP a 90 días, intentos y plazo en meses
  (#411). Stash viejo del 12/11 respaldado en `~/respaldos/` (sha256 en el reporte) y descartado.
