# Plan por fases: estructura de carpetas del backend (épica #586)

Estado: **plan, sin movimientos**. Este documento no mueve archivos ni cambia imports. Cada fase de abajo es un PR
propio, y cada uno lo decide el dueño antes de ejecutarse (ver «Decisiones para el dueño»). Medido el 12/12/2026 sobre
`develop` en `90438f5`, con lectura de `backend/src`, `backend/tests/arquitectura` y `scripts/`. Las cifras de
importadores son conteos con `grep` (aproximados); cada fase las vuelve a contar antes de mover.

Relacionados: #586 (épica), `docs/estructura-objetivo.md` (la estructura de llegada, verificada por `backend/tests/arquitectura/test_estructura.py`), `CLAUDE.md` de la orquestación («Arquitectura común de los servicios FastAPI», decisión del
02/12/2026, opción A), `backend/tests/arquitectura/test_dependencias.py`.

## 1. Estado actual, medido

| Contexto | Archivos `.py` | Líneas | Forma hoy | Forma objetivo (opción A) |
|---|---|---|---|---|
| `catalogo` | 4 | 197 | plano, sin capas; núcleo compartido, solo stdlib | ver decisión 1 |
| `asistente` | 8 + 11 en `domain/asistente` | 385 + dominio | ya tiene `adapters/`, `application/`; dominio arriba | igual (solo revisar reglas) |
| `composicion` | 7 | 625 | plano; raíz de composición (único que importa `presupuestador`) | `composicion/aplicacion` y `composicion/adaptadores` (decisión 2) |
| `cotizaciones` | 72 (14 en `cotizaciones/domain`) | 7 617 | ya tiene `adapters/`, `application/`, `infrastructure/`, y **dominio propio** | dominio en `domain/cotizaciones` (fase 6) |
| `presupuestador` | 38 en 4 contextos | 2 111 | ya tiene `<ctx>/adapters`, `<ctx>/application`; dominio arriba | igual |
| `domain/` (arriba) | 57 en 6 carpetas | 3 336 | dominio de `presupuestador` y de `asistente` | dominio por contexto (02/12) |

Hallazgos que cambian el plan original de la épica:

- **Dos caminos de dominio**: el dominio de `cotizaciones` está en `src/cotizaciones/domain/`, y el de los demás
  contextos en `src/domain/<contexto>/`. La regla de `test_dependencias.py` trata `domain.<ctx>` como
  `presupuestador.<ctx>.dominio`; así, `domain/asistente` y `cotizaciones/domain` quedan mal clasificados.
- **`cotizaciones` y `presupuestador` ya tienen la forma de destino** (capas por carpeta). Sus fases de mover solo
  resuelven lo que sobra (el dominio de cotizaciones, en la fase 6). Las fases 4 y 5 son de verificación.
- **`asistente` también tiene su forma**: solo su dominio, que ya está arriba, y una importación de `cotizaciones`
  hacia `asistente` (`cotizaciones/infrastructure/asistente.py`) que el plan no arregla (es un cambio de
  dependencia, no de carpeta).
- **`catalogo` y `composicion` son los únicos planos**: son las dos fases de movimiento real.

## 2. Decisiones para el dueño (nivel 3, con recomendación)

1. **¿`catalogo` se mueve a `domain/catalogo/` o queda como núcleo compartido en `src/catalogo/`?**
   - A) Quedarse en `src/catalogo/` (**recomendada**): hoy es el «núcleo compartido» que nombra el test de
     dependencias y el contrato de la épica. Mover no aporta nada y cambia 25 archivos de importación.
   - B) Mover a `domain/catalogo/`: alinea con «dominio por contexto», pero obliga a cambiar la regla de
     `test_dependencias.py` que hoy trata `catalogo` como nombre fijo.
   - Si el dueño elige A, la fase 1 se reduce a verificación.
2. **¿`composicion` se parte en `aplicacion/` y `adaptadores/`?** (`composicion` no tiene dominio propio; sus archivos
   son de aplicación o de adaptador.) Recomendación: sí, porque no tiene importadores de fuera (cero) y la partición
   no cambia comportamiento. Ojo: es la raíz que puede importar `presupuestador`, y la regla
   `RAIZ_DE_COMPOSICION = "composicion"` (`test_dependencias.py:152`) tiene que seguir apuntando a la carpeta.
3. **¿Las capas se llaman `application`/`adapters` (nombres actuales) o `aplicacion`/`adaptadores` (decisión del
   02/12)?** Recomendación: **no renombrar dentro de estas fases**. El renombre es una fase aparte (7), con su propio
   PR, para no mezclar movimiento con nombres.
4. **Dominio de `cotizaciones`** (fase 6): `domain/cotizaciones/` (recomendada, coherente con la decisión del 02/12).

## 3. Reglas de ejecución

- **No mezclar movimiento con comportamiento.** Cada PR de fase solo mueve archivos y reescribe imports (`from X` →
  `from Y`). No cambia lógica, nombres de funciones ni firmas, ni agrega ni quita dependencias.
- **Tests en verde antes y después.** Antes de mover, `./scripts/ci.sh` en verde en `develop` (sobre un checkout limpio).
  Después, el mismo comando en el PR, y el resultado en el PR.
- **Un movimiento por PR**, con el commit de movimiento separado del commit de reglas de arquitectura (si las hay).
  Si el commit de reglas falla, el de movimiento sigue siendo válido por sí solo.
- **Tamaño**: cada PR por debajo de 400 líneas cambiadas (adiciones más borrados). Un `git mv` puro cuenta casi cero;
  lo que cuenta son las líneas de `import` reescritas.
- **Usar `git mv`** para conservar el historial. Verificar con `git log --follow` después del PR.
- **Sin movimiento de datos ni de servidor.** Ninguna fase toca el VPS, el instalador ni la base de datos.

## 4. Fases

Orden: de la más chica a la más grande, como pidió la orquestadora. Las fases 3 y 4 son las únicas grandes; la 6 es la
de los dos caminos de dominio.

### Fase 0: inventario y línea base (sin PR de código)

- Archivos: ninguno.
- Acción: congelar la lista de importadores por contexto (la tabla de la sección 1) y guardar el resultado de
  `./scripts/ci.sh` en `develop` como línea base.
- Pruebas de arquitectura que cambian: ninguna.
- Riesgo: bajo. Rollback: no aplica.

### Fase 1: `catalogo`

- Archivos afectados: `src/catalogo/{__init__,formato,opciones,valores}.py`. Con la decisión 1A, ninguno.
- Imports a reescribir: con 1B, en 25 archivos de `src/` fuera de `catalogo` (`cotizaciones/` 10, `domain/` 6,
  `presupuestador/` 7, `composicion/` 2), y en `backend/tools/datos_sinteticos.py` (dos líneas).
- Pruebas de arquitectura que cambian: con 1B, `test_dependencias.py` (la regla de `catalogo`, líneas 63, 65 y 107) y el
  mapeo de `domain.<ctx>` (líneas 51-54), que no debe atribuir `catalogo` a `presupuestador`.
- Riesgo: medio con 1B (muchos importadores, pero cambio mecánico); bajo con 1A.
- Rollback: `git revert` del PR. Sin datos.

### Fase 2: `asistente`

- Archivos afectados: ninguno de la forma actual. El dominio ya está en `src/domain/asistente/`.
- Acción: verificar que la regla de `test_dependencias.py` clasifica bien `domain.asistente` (hoy lo toma como
  `presupuestador.asistente.dominio`) y corregir el mapeo, en un commit de reglas, sin mover archivos.
- Imports a reescribir: ninguno.
- Pruebas de arquitectura que cambian: `test_dependencias.py` (mapeo de `domain.<ctx>`, si el contexto no pertenece a
  `presupuestador`).
- Deuda que queda fuera de la fase (no es de carpetas): `cotizaciones/infrastructure/asistente.py` importa
  `asistente`. Va a decisión aparte, porque cambiar esa dependencia es cambio de arquitectura.
- Riesgo: bajo. Rollback: `git revert` del commit de reglas.

### Fase 3: `composicion`

- Archivos afectados: `src/composicion/{__init__,costo_sku,fuentes_precios,lista_intercambio,precios,
  registrar_valor_lista,valores_lista}.py` (7 archivos, 625 líneas).
- Acción (decisión 2A): partir en `composicion/aplicacion/` y `composicion/adaptadores/`, según el archivo. Hay que
  leer cada archivo antes del PR y clasificarlo; la regla es que un archivo que solo lee o escribe en disco, red o
  base de datos va a `adaptadores/`.
- Imports a reescribir: dentro de `composicion/` (cero importadores externos, según el conteo). Los tests
  de `backend/tests/composicion/` (6 archivos) y los scripts con `python -m composicion...` si los hay (revisar en la
  fase; el conteo de `scripts/` no los encontró).
- Pruebas de arquitectura que cambian: `RAIZ_DE_COMPOSICION` en `test_dependencias.py` (línea 152) sigue siendo la raíz;
  si la raíz pasa a ser `composicion/aplicacion/`, hay que ajustar la constante, no la regla.
- Riesgo: medio: la raíz de composición es la que cablea el resto; un import roto aquí rompe el arranque. Mitigación:
  `tests/e2e` y el arranque de la app en la fase.
- Rollback: `git revert` del PR.

### Fase 4: `cotizaciones` (verificación, sin mover el dominio)

- Archivos afectados: ninguno de capas. Tiene `adapters/`, `application/`, `infrastructure/`.
- Acción: verificar que las capas cumplen la regla (`test_dependencias.py`, `test_cotizaciones_*`) y la allowlist de
  `test_clean_design.py` (claves `cotizaciones/adapters/...`). No mover nada: el dominio se mueve en la fase 6.
- Imports a reescribir: ninguno en esta fase.
- Pruebas de arquitectura que cambian: ninguna.
- Riesgo: bajo. Rollback: no aplica.

### Fase 5: `presupuestador` (verificación)

- Archivos afectados: ninguno. Ya tiene `<ctx>/adapters` y `<ctx>/application` para sus cuatro contextos.
- Acción: verificar que `test_presupuestador_respeta_las_capas_y_los_contextos` pasa sin cambios, y revisar las claves
  de `test_clean_design.py` (`presupuestador/precios/adapters/valores_lista.py`, `presupuestador/costeo/adapters/...`).
- Pruebas de arquitectura que cambian: ninguna.
- Riesgo: bajo. Rollback: no aplica.

### Fase 6: los dos caminos de dominio

- Problema: el dominio de `cotizaciones` vive en `src/cotizaciones/domain/` (14 archivos, 24 archivos lo importan),
  y el de los demás contextos en `src/domain/<ctx>/`.
- Acción (decisión 4): `git mv src/cotizaciones/domain src/domain/cotizaciones`, y reescribir `cotizaciones.domain.*`
  a `domain.cotizaciones.*` en todo `src/` y `tests/`. Es un movimiento puro.
- Pruebas de arquitectura que cambian:
  - `test_dependencias.py`: la regla `cotizaciones.domain` (líneas 137-138, 159-163) pasa a `domain.cotizaciones`, y
    el mapeo de `domain.<ctx>` → `presupuestador.<ctx>.dominio` deja de aplicarse a `cotizaciones`.
  - `test_cotizaciones_y_presupuestador_no_se_importan` sigue igual, con el nombre nuevo.
- Riesgo: medio-alto: el dominio de cotizaciones es el más nombrado (111 archivos de tests lo mencionan, conteo textual). Mitigación: el
  movimiento va en un commit, sin cambios de lógica; `mypy` y la suite completa tienen que pasar sin tocar un test.
- Rollback: `git revert` del PR; sin datos.

### Fase 7 (opcional, decisión 3): nombres de capas

- Renombrar `application` → `aplicacion` y `adapters` → `adaptadores` según la decisión del 02/12.
- Es solo renombre; va en su propio PR y solo después de las fases 1-6.
- Pruebas de arquitectura: `SINONIMOS_DE_CAPA` de `test_dependencias.py` (línea 41) ya acepta ambos nombres; hay que
  quitar la sinonimia cuando el renombre esté completo.

## 5. Pruebas de arquitectura: qué cambia en cada fase

| Prueba | Fases en las que puede cambiar | Motivo |
|---|---|---|
| `test_dependencias.py` (reglas por contexto, mapeo `domain.<ctx>`, `catalogo`, `composicion`) | 1, 2, 3, 6, 7 | nombres de paquete y de raíz |
| `test_clean_design.py` (allowlist de intermediarios por ruta) | ninguna esperada; revisar en 4 y 5 | las claves son rutas de archivo |
| `test_margenes_no_se_mezclan.py` (ruta `domain/precios/indicadores.py`) | ninguna (no se mueve `domain/precios`) | |
| `test_god_components.py` (líneas, métodos, complejidad) | ninguna | no depende de la ruta |
| `test_main_al_final.py` (scripts) | ninguna | |

## 6. Riesgos generales

- **Imports relativos o rutas en strings**: `mypy` y `pytest` (con `pythonpath = ["src"]`) detectan los rotos en
  import; las rutas en strings (la allowlist, `INDICADORES` en `test_margenes_no_se_mezclan.py`) no, y hay que buscarlas
  con `grep` antes de cada PR.
- **Empaquetado**: `scripts/empaquetar.sh` arma el paquete con `git archive`. Un movimiento de carpetas cambia lo que
  entra al paquete; `tests/deploy/test_empaquetar_reproducible.py` lo verifica en cada PR.
- **Historial**: `git mv` conserva el historial; verificar con `git log --follow`.

## 7. Criterio de cierre

La épica se cierra cuando: (a) las fases 1-6 (o 1A en su lugar) están en `develop` con `./scripts/ci.sh` en verde en
un checkout limpio; (b) `test_dependencias.py` clasifica todos los paquetes de `src/` sin excepciones no documentadas;
(c) no queda ningún `cotizaciones.domain` ni `presupuestador` en `src/domain/`. La fase 7 es opcional y se decide aparte.
