# Margen sobre el costo completo (decisión del dueño, 23/11/2026)

Glosario de costo, margen y precio: [margenes-glosario-y-flujo.md](margenes-glosario-y-flujo.md) (las definiciones viven allá).

Decisión del dueño, **contra la recomendación del SPEC 11**: el margen se aplica sobre el **costo completo** (costo variable + mano de obra fija absorbida por bolsa), sin IVA. El precio se calcula sobre el costo completo (base vigente desde #545). Este documento dice qué calcula el costeador, qué falta y cómo se verifica. No cambia código.

## 1. Qué calcula hoy el costeador (`backend/src/presupuestador/costeo/`)
- `costeador.py`, `Costeador.costear()` ya devuelve **los dos costos** por bolsa buena (`CostoPorBolsa`):
  - `costo_variable` = papel + pegamento + mano de obra variable.
  - `costo_estandar` = `costo_variable` + mano de obra fija absorbida. **Es el costo completo.**
- `precios/application/precios_costo_mas_margen.py` elige la base con `base_margen` (`_precio`): con `completo` (default) usa `CostoDeCombinacion.costo_completo` (`costo_estandar`); con `variable` usa `costo_variable`. El selector ya existe (#545, vigente desde 30/11).
- Conclusión: el costo completo **ya se calcula y ya define el precio**; faltan los parámetros de la mano de obra fija (abajo).

## 2. Fórmula del costo completo (la que implementa el código)
Por bolsa buena, para una tirada de `n` bolsas en la máquina `m`:
- Tasa de bolsas buenas por hora: `tasa = velocidad_ideal × A × P × Q(n)`
- Preparación por bolsa: `prep = horas_de_preparacion / n`
- Mano de obra fija absorbida: `MO_fija_absorbida = costo_hora_fijo × (prep + 1 / tasa)`
- Costo completo: `costo_estandar = papel + pegamento + MO_variable + MO_fija_absorbida`
- **Precio con margen sobre el completo:** `precio = costo_estandar × (1 + margen)`, sin IVA, redondeado a centavos.

Lo que el SPEC 11 pide y el código **todavía no** aplica: `costo_hora_fijo` debe ser el costo por **hora productiva** (`MO_fija` dividido las horas productivas, no las pagadas), y la capacidad ociosa `MO_fija × (1 − O1)` se reporta aparte, fuera del precio.

## 3. Parámetros del YAML no versionado (`PARAMETROS_COSTOS_RUTA`)
Nombres según `docs/referencia/parametros-costos.ejemplo.yaml`. **Sin valores** en este documento.

| Parámetro | Unidad | Estado hoy | Qué falta |
|---|---|---|---|
| `maquinas.<m>.costo_hora_fijo` | $ por hora **productiva** | Existe, descripto como "por hora de operación fija" | Aclarar que es por hora productiva, o que el cargador reciba `MO_fija` y las horas productivas y las divida |
| `maquinas.<m>.costo_hora_variable` | $ por hora de operación | Existe | Nada |
| `maquinas.<m>.velocidad_ideal_por_hora` | bolsas por hora | Existe | Confirmar si cambia con formato o gramaje |
| `maquinas.<m>.disponibilidad` (A), `performance` (P) | 0 a 1 | Existe | Nada |
| `maquinas.<m>.horas_de_preparacion` | horas por tirada | Existe | Nada |
| Dotación mínima por máquina y turno | personas, $ | **No existe** | Para derivar `MO_fija` por hora |
| Horas productivas (sin ausentismo, capacitación, limpieza) | horas por turno | **No existe** | Para derivar la hora productiva |
| Ocupación O1 | 0 a 1 | **No existe** | Solo para reportar capacidad ociosa, no para el precio |
| `precios.base_margen` | `variable` o `completo` | **Existe** (#545) | Nada. Default `completo`, decisión del 23/11 |

## 4. Efecto en tiradas chicas (ejemplo con números FICTICIOS)
Datos ficticios de prueba (no son de MadyPack): bolsa Kraft marrón 12 × 8 × 19 cm, sin manija ni logo, margen 30 %. Los valores salen del código con los datos de `tests/presupuestador/costeo/`.

| Bolsas en la tirada | Costo variable | MO fija absorbida | Costo completo | Precio sobre variable | Precio sobre completo |
|---|---|---|---|---|---|
| 500 | 0,47 | 0,76 | 1,23 | 0,61 | **1,60** |
| 1.000 | 0,37 | 0,46 | 0,83 | 0,48 | **1,08** |
| 5.000 | 0,29 | 0,22 | 0,51 | 0,38 | **0,66** |
| 20.000 | 0,28 | 0,17 | 0,45 | 0,36 | **0,58** |

Lectura: con la base completa, el precio por bolsa **sube** en tiradas chicas, porque la preparación y la hora fija se reparten entre menos bolsas. En una tirada de 500, el precio sobre completo es más del doble que sobre variable. Por eso el precio por bolsa depende fuertemente de la tirada. Este comportamiento es el esperado con la decisión del dueño, pero conviene presentarlo a ventas, porque el precio de referencia cambia con la cantidad.

## 5. Costo variable como dato informativo (piso de contribución)
- `CostoPorBolsa.costo_variable` ya existe y queda disponible para quien lo consulte (piso de contribución). **No define el precio** cuando la base es `completo`.
- La salida pública de `generar_lista_precios` (retirado: el generador legacy se borró; la lista v2 sale de composicion/lista_intercambio.py) **no** incluye costos ni márgenes (lo verifica `tests/`). El costo variable se expone por la API interna del costeador, no en el JSON de la lista.

## 6. Cómo se verifica con las 80 combinaciones
1. Con un YAML de prueba (datos ficticios en `tmp_path`), calcular para cada una de las 80 combinaciones el costo variable y el completo, a tirada de referencia (1.000).
2. Comprobar: `costo_estandar ≥ costo_variable` en todas; `precio(completo) ≥ precio(variable)` con el mismo margen; las combinaciones con manija o logo sin costo siguen sin precio.
3. Comprobar que la lista pública solo tiene precios (test existente).
4. Con datos reales (los carga el dueño): repetir y revisar que ninguna combinación quede en `null` por falta de parámetros nuevos.

## 7. Estimación y propuesta (si el dueño confirma)
- **PR 1, selector de la base del margen** (`precios.base_margen`, default `completo`): **hecho** (#545).
- **PR 2, parámetros de hora productiva** (dotación, horas productivas y ocupación O1 en el YAML, derivación de `costo_hora_fijo` por hora productiva, validación y tests): ~4 h, más el acuerdo del dueño sobre la dotación.
- **PR 3, verificación de las 80 combinaciones** y reporte de capacidad ociosa aparte: ~2 h.
- Total pendiente: ~6 h de repo, apilados, cada uno bajo 400 líneas. Lo del dueño: confirmar la dotación, las horas productivas y la ocupación O1.

## 8. Qué se necesita del dueño (solo datos, nunca por chat)
- Dotación mínima por máquina y turno, y costo total de esa dotación por mes.
- Horas productivas por turno (sin ausentismo, capacitación ni limpieza).
- Ocupación O1 de referencia.
- Para ventas, solo presentar el efecto de la base completa en tiradas chicas (tabla del punto 4). La base ya está decidida (23/11/2026), no está pendiente de confirmación.
