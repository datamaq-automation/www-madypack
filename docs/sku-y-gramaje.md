# SKU propio con gramaje: diseño de identidad, lista y correspondencia

Glosario de costo, margen y precio: [margenes-glosario-y-flujo.md](margenes-glosario-y-flujo.md) (las definiciones viven allá).

Estado: diseño (29/11/2026). Decisión del dueño: respetar las planillas de Google; el código de producto es el SKU
propio (`120819M100SML` = modelo, papel M|B, gramaje 080|100, sufijo) con el gramaje incluido. `BOLSA-xxx` se retira
con un alias temporal. El catálogo público del sitio **no cambia** (lo decide ventas).

## 1. El gramaje entra en la identidad de la bolsa

Hoy `Combinacion` = papel, manija, medida, logo (sin gramaje). El gramaje vive en el YAML por papel
(`gramaje_por_papel`), así que dos SKU con el mismo papel y distinto gramaje costean igual: **error**.

| Opción | Ventajas | Desventajas |
|---|---|---|
| A. Agregar `gramaje` a `Combinacion` | Un solo tipo | Rompe la clave pública y los 88 casos del catálogo y del sitio |
| B. Tipo `Sku` = `Combinacion` + gramaje; el catálogo público sigue igual (**recomendada**) | El sitio no cambia; el costeo y la lista usan el SKU | Hay dos tipos y una correspondencia entre ellos |
| C. Gramaje como parámetro extra en el costeador | Mínimo cambio | El gramaje queda fuera de la identidad: la lista puede costear mal |

**Recomendada: B.** `Sku(combinacion, gramaje)` es la clave de costo y de lista. El costeador toma el gramaje del SKU
(no del papel). Kilos de papel y costo cambian con el gramaje; el precio del kilo sigue por papel.

**YAML:** `precio_del_kilo_de_papel` queda por color. `gramaje_por_papel` se reemplaza por el gramaje de cada SKU
(tabla SKU → gramaje). Mientras dure la transición, `gramaje_por_papel` se acepta como valor por defecto y se avisa.
Sin gramaje para un SKU, su costo queda pendiente (nunca se asume 100 g).

## 2. La lista y el formato de intercambio pasan a SKU

Hoy la lista recorre las 88 combinaciones y el formato v1 valida `BOLSA-001..088` y `CARGO-001` (xubio-api lo valida).
Eso ya no alcanza: la lista debe incluir **todos los productos del stock** (28 SKU, `120840`, descartables y los 7
modelos sin catálogo), no solo las 88 combinaciones.

| Opción | Ventajas | Desventajas |
|---|---|---|
| A. Versión 2 del formato con `codigo` = SKU (validado por xubio-api) | Limpio; la v1 queda para historial | Cambio de contrato coordinado con xubio-api |
| B. Mantener v1 y mapear SKU → alias `BOLSA-xxx` | Sin cambio de contrato | Sigue atado a 88 claves; no cubre los SKU fuera del catálogo |
| C. Alias temporal solo en la correspondencia (transición) | Migración por pasos | Dos claves durante la transición |

**Recomendada: A**, con C como transición mientras xubio-api acepta la v2. La lista se genera desde la **tabla de SKU**,
no desde las 88 combinaciones. Impacto en #301 (mergeado): el generador pasa de recorrer combinaciones a recorrer SKU;
el comando y el formato cambian, las pruebas se rehacen.

## 3. Correspondencia SKU ↔ catálogo del sitio

Tabla única con: `sku`, `gramaje`, `modelo`, `papel`, `manija`, `impresion`, `visible_en_sitio` (bool),
`combinacion` (si tiene equivalente en el catálogo) y `alias_bolsa` (transición).

- Los SKU con equivalente visible en el sitio **cubren** el catálogo público; el sitio sigue mostrando las medidas
  que ventas aprueba (no se toca).
- Los 7 modelos sin catálogo (`221020`, `221230`, `221241`, `261241`, `281236`, `281241`, `301643`) y los SKU sin
  equivalente público quedan **solo en Xubio** (`visible_en_sitio = false`). Nunca se muestran en el sitio.
- El SKU `120840` no aparece en la hoja STOCK: no se deduce; se toma de la planilla de pedidos (pendiente).
- Los descartables `DESC-<MODELO>` van a Xubio como productos, sin costo de bolsa.

## 4. Riesgos y pendientes

- Cambiar la clave en Xubio y en la lista a la vez: coordinar con xubio-api (fecha de corte) y congelar la lista
  anterior como historial (versión 1).
- Sufijos distintos de `SML` (manijas, impresión): no aparecen en el libro; no se inventan.
- Pendientes del dueño: significado de los sufijos, si los 7 modelos son bolsas vigentes, si `120840` está
  descontinuado, y el gramaje de cada SKU.
