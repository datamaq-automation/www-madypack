# Proceso productivo: etapas, rutas, brechas con el costeo y diseño

Glosario de costo, margen y precio: [margenes-glosario-y-flujo.md](margenes-glosario-y-flujo.md) (las definiciones viven allá).

Estado: análisis (29/11/2026). Fuente: el diagrama de flujo que compartió el dueño y su descripción. Las rutas se
derivan de él. Lo que depende de las columnas de la planilla de producción (manijas, impresión, delivery) queda
marcado **a confirmar**: no se leyó la planilla en este documento. No hay valores reales.

## 1. Etapas

| # | Etapa | Propia o externa | Entrada | Salida | Depósito de salida |
|---|---|---|---|---|---|
| E1 | Cortado de bobina | Externa (taller) | Bobina | Papel cortado | — |
| E2 | Cuerdas retorcidas 1 | Propia | Hilo o cuerda de origen | Cuerda intermedia | — |
| E3 | Cuerdas retorcidas 2 | Propia | Cuerda intermedia | Cuerda terminada | — |
| E4 | Confección de manijas | Propia | Cuerda terminada | Manija | — |
| E5 | Pegado manual de manijas | Propia | Papel cortado o bolsa + manija | Bolsa con manija | — |
| E6 | Confección e impresión de bolsas | Propia | Papel cortado | Bolsa impresa | — |
| E7 | Impresión de bolsas | Externa (taller) | Bolsa lisa | Bolsa impresa | — |
| E8 | Bolsa delivery (con manijas) | Propia | Bolsa con manija | Bolsa delivery | — |

Depósitos (puntos de stock): **D1 bobinas**, **D2 bolsas lisas**, **D3 bolsas a despachar** (expedición), y el
depósito de **D0 bobinas de origen** si se separa de D1 (a confirmar).

## 2. Rutas principales

Derivadas del diagrama. Cada ruta es una secuencia de etapas. El costo de una bolsa sale de su ruta.

| Ruta | Secuencia | Manijas | Impresión | Delivery |
|---|---|---|---|---|
| R1 | E1 → E2 → E3 → E4 → E5 → D2 → E7 → D3 | Sí | Externa | No |
| R2 | E1 → D2 → E7 → D3 | No | Externa | No |
| R3 | E1 → E6 → D3 (directo) | No | Propia | No |
| R4 | E1 → E2 → E3 → E4 → E5 → E6 → D3 | Sí | Propia | No |
| R5 | E1 → E2 → E3 → E4 → E5 → E8 → D2 → D3 | Sí | — | Sí |
| R6 | D2 → D3 (lisas sin impresión) | No | No | No |

Notas:
- R3 y R4 pasan por E6 (impresión propia). R5 pasa por E8 hacia el depósito de lisas.
- Las rutas son las **principales**. Una combinación de la planilla que no encaja (p. ej. con impresión y sin
  manija en un formato especial) se modela como ruta adicional, no como excepción en el código.
- **A confirmar:** qué columna de la planilla indica manijas, impresión y delivery, y si R3 y R4 se usan en la práctica.

## 3. Brechas contra el modelo de costos actual

Hoy el costeo (`presupuestador/costeo/`) tiene: papel, pegamento, mano de obra variable (máquina), mano de obra fija
absorbida, manija y logo como importes por bolsa, costos fijos en tres grupos y capacidad normal. Lo que falta:

| Brecha | Qué falta | Impacto |
|---|---|---|
| Tercerización | Cortado (E1) e impresión externa (E7) como elemento del costo; hoy no existe | El costo de R1, R2 y R5 queda incompleto |
| Cuerdas y materiales de manija | Hilo, cuerda intermedia y cuerda terminada (E2 a E4) | La manija tiene un costo que hoy es un importe fijo sin detalle |
| Costo por ruta | Ninguno: el costo es por combinación, no por ruta | No hay forma de costear R2 contra R4 |
| Capacidad por etapa | Solo capacidad de la línea completa | No se ve el cuello de botella (la etapa que limita el ritmo) |
| Depósitos como stock | No hay puntos de stock | No se sabe qué papel, cuerda o bolsa lisa hay disponible |
| Mermas por etapa | La merma es por tirada, no por etapa | No se localiza la pérdida |
| Horas por etapa | Solo horas de máquina | No se mide el trabajo manual (E5, E8) |

## 4. Diseño con DDD y SOLID

Contexto nuevo **Producción** (o ampliar Costeo con un subcontexto de rutas). Opciones:

| Opción | Ventajas | Desventajas |
|---|---|---|
| A. Subcontexto «Rutas» dentro de Costeo | Reusa lo existente; poco movimiento | Costeo crece; la ruta mezcla costo y proceso |
| B. Contexto nuevo «Producción» con etapas y rutas (**recomendada**) | Separa el proceso (qué pasa) del costo (cuánto cuesta); la ruta es un dato, no código | Hay que mover la relación etapa-costo a un puerto |
| C. Costo por combinación con ruta fija en el código | Simple | Cambiar una ruta exige cambiar código; viola «valores fuera del código» |

**Recomendada: B.** Objetos de valor:
- `Etapa`: nombre, tipo (propia o externa), elemento del costo que absorbe (ver §5), depósito de salida.
- `Ruta`: nombre, secuencia de etapas, indicadores (manijas, impresión, delivery), vigencia.
- `CostoDeEtapa`: costo por bolsa de una etapa en una ruta, con vigencia; `None` = pendiente.

**Costo de ruta** = suma de los costos de sus etapas, con la misma regla del alcance que ya existe: si falta una
etapa, la ruta queda pendiente. No se suma cero.

**Tercerización como estrategia:** `CortadoExterno` e `ImpresionExterna` son costos por bolsa del proveedor, con
vigencia; `CortadoPropio` e `ImpresionPropia` son costos de máquina y mano de obra. Las etapas eligen su estrategia
por datos, sin `if` por ruta.

**Capacidad por etapa:** reusa `PoliticaDeCapacidadNormal` por etapa. El cuello de botella es la etapa con menor
capacidad normal dentro de la ruta; la capacidad de la ruta es esa.

**Lo que no se rompe:** el costeo actual por combinación sigue valiendo como costo de la ruta por defecto de cada
combinación (ver §6). La migración es por datos, no por reescritura.

## 5. Elementos del costo nuevos

- **Tercerización:** cortado externo e impresión externa, como elemento propio.
- **CuerdasYManijas:** materiales de cuerda y manija (E2 a E4), separados del importe actual de manija.
Los demás elementos (papel, pegamento, mano de obra, indirectos, administración, comercialización, financieros) no cambian.

## 6. Qué parte entra en Xubio

| Dato | ¿Va a Xubio? | Cómo |
|---|---|---|
| Depósitos D1, D2, D3 | Sí | Depósitos de Xubio (`depositos`) y stock (`productoStock`) |
| Bobinas y cuerdas como productos de compra | Sí | Productos de compra con costo de última compra |
| Bolsas lisas como producto con stock | Sí | Producto con stock en D2 |
| Bolsas terminadas (88 SKU) | Sí (ya previsto) | Productos de venta |
| Rutas, etapas, mermas, horas | No | Son de costeo, quedan en www-madypack (MySQL) |
| Costo por ruta | No | Costo calculado, no un dato de Xubio |

## 7. Pendientes del dueño

- Confirmar las rutas R1 a R6 y las columnas de la planilla que las indican.
- Costo de cortado y de impresión externos (proveedores): con vigencia.
- Costo de cuerdas y manijas por etapa.
- Si el depósito de bobinas y el de origen son el mismo (D0 y D1).
