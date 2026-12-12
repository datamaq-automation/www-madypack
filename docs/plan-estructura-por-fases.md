# Plan por fases: estructura de la plantilla en el backend (épica #586)

Estado: **plan, sin movimientos**. Cada fase es un PR propio a `develop`, con menos de 400 líneas cambiadas (adiciones
más borrados), `./scripts/ci.sh` en verde y sin tocar `frontend/`. Ningún PR de fase mezcla un movimiento con un cambio
de comportamiento. La estructura de llegada está en `docs/estructura-objetivo.md` (decisiones M0 a M6).

Medido el 12/12/2026 sobre `develop` en `48521ce`. Los conteos de importadores son `grep` aproximados; cada fase los
vuelve a contar antes de mover.

## 1. Punto de partida

| Pieza | Archivos `.py` (sin `__init__`) | Líneas | Destino (M0 a M6) |
|---|---|---|---|
| `catalogo/` | 3 | 197 | `domain/catalogo/` (M1) |
| `asistente/` | 5 | 385 | `application/asistente/`, `adapters/asistente/`; su dominio ya está en `domain/asistente/` |
| `composicion/` | 6 | 625 | `infrastructure/composicion/` (M2) |
| `presupuestador/costeo/` | 16 | 1 394 | `application/costeo/`, `adapters/costeo/`; dominio en `domain/costeo/` |
| `presupuestador/precios/` | 8 | 643 | `application/precios/`, `adapters/precios/`; dominio en `domain/precios/` |
| `presupuestador/presupuestos/` e `integracion_xubio/` | 0 (solo `__init__`) | 6 cada uno | sin código propio; dominio en `domain/presupuestos/` e `domain/integracion_xubio/` |
| `cotizaciones/domain/` | 13 | 1 240 | `domain/cotizaciones/` (M0) |
| `cotizaciones/application/` | 10 | 1 225 | `application/cotizaciones/` |
| `cotizaciones/adapters/` | 17 | 2 185 | `adapters/cotizaciones/` |
| `cotizaciones/infrastructure/` | 20 | 2 965 | `infrastructure/fastapi/`, `infrastructure/settings/`, `infrastructure/operacion/` (M3) |

Hallazgos:

- `presupuestador/presupuestos` e `integracion_xubio` no tienen código de capa: sus fases son de limpieza, no de movimiento.
- El dominio de `cotizaciones` está en `cotizaciones/domain/`, pero la plantilla lo quiere en `domain/`. Esto se resuelve
  en la fase de cotizaciones (F5a), no antes.
- Hay 39 `__init__.py` con contenido (cabeceras SPDX). La plantilla los quiere vacíos (M5); se resuelve en la última fase.

## 2. Orden de fases

De la más chica a la más grande, por líneas. `cotizaciones` (7 617 líneas) va al final y se parte en cuatro PR porque
un solo PR no entra en 400 líneas.

| Fase | Contexto | Archivos afectados | Importadores externos (aprox.) | Estimación del PR |
|---|---|---|---|---|
| F0 | inventario y línea base | ninguno | — | 0 (sin PR de código) |
| F1 | `catalogo` | 3 de `catalogo/` | 25 en `src/`, 1 en `tools/`, ~48 textuales en tests | ~70 líneas |
| F2 | `asistente` | 5 de `asistente/` | 1 en `src/` (`cotizaciones/infrastructure/asistente.py`), 13 archivos de tests | ~60 líneas |
| F3 | `composicion` | 6 de `composicion/` | 0 en `src/`, 6 archivos de tests | ~90 líneas |
| F4a | `presupuestador/costeo` (adapters) | 8 archivos | ~25 | ~120 líneas |
| F4b | `presupuestador/costeo` (application) | 8 archivos | ~25 | ~120 líneas |
| F4c | `presupuestador/precios` | 8 archivos | ~14 | ~110 líneas |
| F4d | `presupuestador` (limpieza de vacíos) | carpetas sin código | — | ~20 líneas |
| F5a | `cotizaciones/domain` → `domain/cotizaciones` | 13 archivos | 24 | ~150 líneas |
| F5b | `cotizaciones/application` → `application/cotizaciones` | 10 archivos | a calcular en la fase | ~200 líneas |
| F5c | `cotizaciones/adapters` → `adapters/cotizaciones` (en dos PR si pasa de 400) | 17 archivos | a calcular | ~300 líneas |
| F5d | `cotizaciones/infrastructure` → `infrastructure/...` (en dos PR) | 20 archivos | a calcular | ~300 líneas |
| F6 | cierre: `main.py`, `__init__` vacíos, reglas finales | ver sección 4 | — | ~150 líneas |

Cada estimación se confirma en el PR con `git diff --stat origin/develop...HEAD`. Si pasa de 400, la fase se parte
antes de abrir el PR.

## 3. Fases, una por una

Para cada fase: `git mv` de los archivos (conserva el historial; verificar con `git log --follow`), reescritura de
los imports `from <viejo>` a `from <nuevo>` en `src/` y `tests/`, y un commit de movimiento separado del commit de
reglas si hay reglas que actualizar.

### F0: inventario y línea base

- Sin PR de código. Congelar la tabla de la sección 1 y `./scripts/ci.sh` en verde en un checkout limpio de `develop`.
- Riesgo: bajo. Rollback: no aplica.

### F1: `catalogo` → `domain/catalogo/`

- Archivos: `src/catalogo/{formato,opciones,valores}.py` (sin `__init__`) → `src/domain/catalogo/`.
- Imports: `from catalogo.` → `from domain.catalogo.` en 25 archivos de `src/`, en `backend/tools/datos_sinteticos.py`
  (2 líneas) y en los tests que los importan.
- Pruebas de arquitectura que cambian: `test_dependencias.py`. `catalogo` deja de ser un nombre de primer nivel: la regla
  «catalogo solo importa stdlib y a sí mismo» (líneas 63, 65 y 107) pasa a `domain.catalogo`. El mapeo `domain.<ctx>` →
  `presupuestador.<ctx>` (líneas 51-54) deja de aplicarse a `catalogo`.
- Riesgo: medio-bajo (cambio mecánico con muchos importadores; `mypy` y `pytest` lo detectan).
- Rollback: `git revert` del PR.

### F2: `asistente` → `application/asistente/` y `adapters/asistente/`

- Archivos: `src/asistente/application/` → `src/application/asistente/`; `src/asistente/adapters/` →
  `src/adapters/asistente/`. `src/domain/asistente/` no se mueve.
- Imports: `from asistente.application` y `from asistente.adapters` en el propio paquete, en
  `cotizaciones/infrastructure/asistente.py` y en `tests/asistente/` (13 archivos).
- Pruebas de arquitectura que cambian: `test_dependencias.py` (mapeo `domain.<ctx>`, líneas 51-54), porque
  `asistente` no pertenece a `presupuestador`. `test_estructura.py` ya espera estas rutas.
- Deuda que queda fuera de la fase: `cotizaciones` importa `asistente`. Es una dependencia entre contextos, no un
  movimiento; va a decisión aparte.
- Riesgo: bajo. Rollback: `git revert`.

### F3: `composicion` → `infrastructure/composicion/`

- Archivos: `src/composicion/*.py` (6) → `src/infrastructure/composicion/`.
- Imports: dentro del paquete y en `tests/composicion/` (6 archivos). Nadie fuera importa `composicion` (conteo cero).
- Pruebas de arquitectura que cambian: `RAIZ_DE_COMPOSICION` (`test_dependencias.py`, línea 152) pasa a
  `infrastructure.composicion`; la regla «solo la raíz importa `presupuestador`» (líneas 168-175) y «nada importa
  composición» (línea 178) se reescriben con el nombre nuevo.
- Riesgo: medio: la raíz de composición cablea el arranque; un import roto aquí rompe la app. Mitigación: `tests/e2e`
  y el arranque en la misma fase.
- Rollback: `git revert`.

### F4: `presupuestador` (costeo y precios)

- F4a y F4b: `presupuestador/costeo/adapters` → `adapters/costeo/` y `presupuestador/costeo/application` →
  `application/costeo/`. Dos PR para quedar debajo de 400 líneas. `domain/costeo/` no se mueve.
- F4c: `presupuestador/precios/{adapters,application}` → `adapters/precios/` y `application/precios/`. `domain/precios/`
  no se mueve.
- F4d: `presupuestador/presupuestos` e `integracion_xubio` no tienen código: se borran sus carpetas vacías, y se
  retira `presupuestador/` cuando queda vacío.
- Imports: `from presupuestador.costeo.adapters` → `from adapters.costeo`, y lo mismo para `application`, en `src/` y
  `tests/presupuestador/` (62 archivos de pruebas; se reescriben solo los que cambian).
- Pruebas de arquitectura que cambian: `test_dependencias.py` (`_infraccion_presupuestador`, líneas 74-85: el bloque
  de contextos del presupuestador pasa a bounded contexts; líneas 107-111 `test_presupuestador_respeta_las_capas...`),
  y `test_clean_design.py` (claves de la allowlist que empiezan con `presupuestador/`, líneas 104 y 107).
- Riesgo: medio: `costeo` es el contexto más grande (25 importadores externos). Mitigación: F4a y F4b por separado.
- Rollback: `git revert` de cada PR.

### F5: `cotizaciones` (la fase más grande)

- F5a: `cotizaciones/domain/` → `src/domain/cotizaciones/`. 24 importadores; las claves de `test_clean_design.py` no lo
  nombran. Pruebas que cambian: `test_dependencias.py`, líneas 119-120 y 137-138 (la regla `cotizaciones.domain`).
- F5b: `cotizaciones/application/` → `src/application/cotizaciones/`.
- F5c: `cotizaciones/adapters/` → `src/adapters/cotizaciones/`. Si pasa de 400 líneas, en dos PR (api/bandeja/correo
  y persistencia/precios/resenas/verificacion/xubio). Las claves de `test_clean_design.py` que empiezan con
  `cotizaciones/adapters/` (líneas 89-101) se reescriben en el PR de cada subcarpeta.
- F5d: `cotizaciones/infrastructure/`: `app.py` → `infrastructure/fastapi/`; `config.py` → `infrastructure/settings/`;
  los comandos de operación (`respaldar_base`, `verificar_respaldo`, `subir_respaldo_r2`, `exportar_cotizaciones`,
  `purga`, `suprimir`, `retencion`, `probar_correo`, `reenviar_pendientes`, `estado_*`, `reloj`, `version`,
  `csp_importmap`, `indexacion`) → `infrastructure/operacion/`. El cableado de `constructor_precios`, `cotizador_asistente` y `asistente` va a `infrastructure/fastapi/` si es arranque, y se decide en la fase.
  En dos PR si pasa de 400 líneas. Los comandos son los que más cambian: `tests/infrastructure/` (28 archivos).
- Riesgo: alto en F5c y F5d por el volumen. Mitigación: cada PR se revisa con la suite completa; si falla, se revierte.

### F6: cierre

- Crear `src/main.py` como entrypoint ASGI (`app = create_app()`), con `create_app` en `infrastructure/fastapi/app.py`.
- Vaciar los 39 `__init__.py` con contenido (decisión M5). Es un cambio mecánico sin efecto en el comportamiento.
- Reemplazar las reglas 4 a 6 de `test_dependencias.py` por las de `test_estructura.py` (sección 4), en un commit
  de reglas aparte. Solo después de que todas las fases anteriores estén mergeadas.
- Quitar de `test_estructura.py` los xfail de las rutas, que deben estar todas en `develop`.

## 4. Pruebas de arquitectura: cambios por fase

Recalculado con la estructura de la plantilla. Las reglas de contexto de `test_dependencias.py` dejan de hablar de
`presupuestador` y pasan a bounded contexts.

| Prueba | Qué cambia | Fases |
|---|---|---|
| `test_dependencias.py`, mapeo `domain.<ctx>` → `presupuestador.<ctx>.dominio` (líneas 51-54) | se quita: `domain/<c>` es el dominio de `c`, sin prefijo `presupuestador` | F1, F2, F4 |
| `test_dependencias.py`, regla de `catalogo` (líneas 63, 65, 107) | `catalogo` pasa a `domain.catalogo` | F1 |
| `test_dependencias.py`, regla de presupuestador (líneas 74-85, 107-112) | pasa a regla de bounded contexts | F4 |
| `test_dependencias.py`, regla de `cotizaciones` (líneas 119-120, 137-138) | `cotizaciones.domain` → `domain.cotizaciones` | F5a |
| `test_dependencias.py`, raíz de composición (líneas 152, 159-178) | `composicion` → `infrastructure.composicion` | F3 |
| `test_dependencias.py`, reglas 4 a 6 de `docs/estructura-objetivo.md` | reemplazadas por `test_estructura.py` | F6 |
| `test_clean_design.py`, allowlist (líneas 89-119) | claves con rutas nuevas | F4, F5c |
| `test_estructura.py` | los xfail de cada ruta se quitan solos al existir; se completan las reglas | todas |
| `test_margenes_no_se_mezclan.py` (ruta `domain/precios/indicadores.py`) | ninguna: `domain/precios` no se mueve | ninguna |
| `test_god_components.py`, `test_main_al_final.py` | ninguna: no dependen de la ruta | ninguna |

## 5. Riesgos generales

- **Rutas en strings**: `mypy` y `pytest` detectan los imports rotos; no detectan las rutas escritas como texto (la
  allowlist, `INDICADORES`). Se buscan con `grep` antes de cada PR.
- **Empaquetado**: `scripts/empaquetar.sh` arma el paquete con `git archive`; `tests/deploy/test_empaquetar_reproducible.py`
  lo verifica en cada PR.
- **Historial**: `git mv` más un commit de movimiento por PR; `git log --follow` para verificar.
- **Sin datos ni servidor**: ninguna fase toca la base de datos, el instalador ni el VPS.

## 6. Criterio de cierre

La épica se cierra cuando: (a) F1 a F6 están en `develop` con `./scripts/ci.sh` en verde en un checkout limpio;
(b) `test_estructura.py` no tiene xfail; (c) no queda `cotizaciones/domain`, `presupuestador/` ni `composicion/` en
`src/`.
