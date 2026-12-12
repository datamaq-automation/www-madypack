# Estructura objetivo del backend (épica #586)

Documento de referencia. Lo verifica `backend/tests/arquitectura/test_estructura.py`: si cambia una ruta de aquí,
cambia el test. El plan de migración, por contexto y con un PR por fase, está en `docs/plan-estructura-por-fases.md`.

Decisión del dueño (12/12/2026): `www-madypack` adopta la estructura de la plantilla
(`datamaq-automation/spec/backend/srs-spec-backend-fastapi.md`, sección 4.3): cuatro capas bajo `src/`, con cada
bounded context dentro de cada capa.

Estado: **objetivo**, no realidad. Las rutas que aún no existen están marcadas como xfail en el test y se desmarcan
cuando cada fase las mueve.

## Árbol

```
backend/src/
  main.py                          entrypoint ASGI (app = create_app()); hoy create_app está en cotizaciones/infrastructure/app.py
  domain/                          CÍRCULO 1: dominio puro, un bounded context por carpeta
    catalogo/                      núcleo compartido (decisión M1)
    asistente/
    cotizaciones/                  hoy en cotizaciones/domain/
    costeo/
    precios/
    presupuestos/
    integracion_xubio/
    remuneraciones/
  application/                     CÍRCULO 2: casos de uso y puertos, por bounded context
    asistente/
    cotizaciones/
    costeo/
    precios/
    presupuestos/
    integracion_xubio/
  adapters/                        CÍRCULO 3: implementaciones de los puertos, por bounded context
    asistente/
    cotizaciones/
    costeo/
    precios/
    presupuestos/
    integracion_xubio/
  infrastructure/                  CÍRCULO 4: frameworks y drivers
    fastapi/                       app.py y routers (thin controllers)
    settings/                      config.py (Settings), logger
    operacion/                     comandos de respaldo, exportes, purga y correo (decisión M3)
    composicion/                   raíz de composición (decisión M2)
```

Los nombres de las subcarpetas de cada capa se mantienen en la primera migración (`use_cases/`, `dtos/`,
`controllers/`, etc. de la plantilla no se exigen todavía). Lo que se fija aquí son las capas y los contextos.

## Decisiones de mapeo

Las tomó la sesión de www-madypack (recomendación implementada, según la instrucción de la orquestadora).

- **M0. Bounded contexts.** Son las carpetas temáticas: `catalogo`, `asistente`, `cotizaciones`, `costeo`, `precios`,
  `presupuestos`, `integracion_xubio` y `remuneraciones`. `presupuestador` deja de ser contexto: es solo el nombre del
  grupo que hoy tiene cuatro subcontextos (`costeo`, `precios`, `presupuestos`, `integracion_xubio`). La regla de
  `test_dependencias.py` ya los trata como contextos separados, así que no cambia la frontera.
- **M1. `catalogo` → `domain/catalogo/`.** Razón: importa solo la biblioteca estándar y no tiene adaptadores; es dato
  de dominio compartido. Queda como el único contexto que todos pueden importar (regla 4 de abajo).
- **M2. `composicion` → `infrastructure/composicion/`.** Razón: es la raíz que cablea adaptadores con MySQL, variables
  de entorno y argparse. Eso es detalle de entrega, no dominio ni aplicación. Sigue siendo el único paquete que puede
  importar `costeo`/`precios`/`presupuestos` (ver regla 6).
- **M3. `cotizaciones/infrastructure/`** se reparte: `app.py` → `infrastructure/fastapi/`; `config.py` →
  `infrastructure/settings/config.py`; los comandos de operación (respaldos, exportes, purga, correo, verificación de
  respaldo) → `infrastructure/operacion/`.
- **M4. Prefijo `src.` en los imports: no se adopta.** La plantilla pide `from src...`. Con `pythonpath = ["src"]` el
  código ya resuelve sus paquetes sin ese prefijo, y cambiarlo reescribe cientos de imports sin beneficio. Se revisa si
  el dueño lo pide.
- **M5. `__init__.py` vacíos (0 bytes).** Se adopta, en la última fase: hoy hay 39 `__init__.py` con contenido (la
  mayoría, cabeceras SPDX). Es un cambio mecánico que no cambia comportamiento.
- **M6. `remuneraciones`.** Va a `domain/remuneraciones/` como contexto propio. Hoy solo lo importan sus propios
  archivos; si una fase encuentra un importador externo, se revisa en esa fase.

## Reglas de dependencia por capa

1. `domain/<c>` importa solo stdlib, `catalogo` y `domain/<c>`. Nada de `application`, `adapters` ni `infrastructure`.
2. `application/<c>` importa solo stdlib, `catalogo`, `domain/<c>` y `application/<c>`. No importa `adapters`,
   `infrastructure` ni frameworks.
3. `adapters/<c>` importa lo de la regla 2, más frameworks y `adapters/<c>`. No importa `infrastructure`.
4. Ningún bounded context importa a otro, salvo `catalogo`. `cotizaciones` y los contextos de `presupuestador`
   (`costeo`, `precios`, `presupuestos`, `integracion_xubio`) no se importan entre sí.
5. `infrastructure` puede importar cualquier capa; nada importa `infrastructure`, salvo `main.py`.
6. Nada importa `infrastructure/composicion` de forma estática. `composicion` es la única raíz que importa `costeo`,
   `precios`, `presupuestos` e `integracion_xubio` a la vez.

Las reglas 1 a 3 las verifica `test_estructura.py`. Las reglas 4 a 6 siguen en `test_dependencias.py` hasta que una
fase las reemplace; `test_dependencias.py` se recalcula en cada fase (ver el plan).

## Rutas obligatorias

Lista leída por `test_estructura.py`. Cada línea es una ruta relativa a `backend/`. Una ruta que no existe marca el test
como xfail; una que existe lo pasa.

- `src/main.py`
- `src/domain/catalogo/`
- `src/domain/asistente/`
- `src/domain/cotizaciones/`
- `src/domain/costeo/`
- `src/domain/precios/`
- `src/domain/presupuestos/`
- `src/domain/integracion_xubio/`
- `src/domain/remuneraciones/`
- `src/application/asistente/`
- `src/application/cotizaciones/`
- `src/application/costeo/`
- `src/application/precios/`
- `src/application/presupuestos/`
- `src/application/integracion_xubio/`
- `src/adapters/asistente/`
- `src/adapters/cotizaciones/`
- `src/adapters/costeo/`
- `src/adapters/precios/`
- `src/adapters/presupuestos/`
- `src/adapters/integracion_xubio/`
- `src/infrastructure/fastapi/`
- `src/infrastructure/settings/config.py`
- `src/infrastructure/operacion/`
- `src/infrastructure/composicion/`

## Excepciones de nombre en domain

Ninguna por ahora. Cada excepción va como `- `contexto/archivo.py`: motivo`, y el test de nombres la lee de aquí.

## Certezas verificadas (12/12/2026)

Medido sobre `develop` antes de mover nada. Son el punto de partida de la refactorización de #586; no cambian la lista de rutas.

1. El código sigue en `backend/src/`. Mover el paquete a `src/` en la raíz queda para después de terminar la refactorización (decisión del dueño, 12/12/2026).
2. Ningún contexto de negocio importa a otro distinto, salvo `catalogo`. Se midieron `domain/`, `application/` y `adapters/` con el árbol AST: cero cruces entre `asistente`, `cotizaciones`, `costeo`, `precios`, `presupuestos`, `integracion_xubio` y `remuneraciones`.
3. El dominio no importa FastAPI, Starlette, `infrastructure`, `adapters`, `application` ni módulos de SQL o SMTP. Medido sobre todo `domain/`: cero casos.
4. Archivos de más de 400 líneas (límite de `test_god_components.py`):
   - `domain/cotizaciones/services.py`: 694 líneas (excepción con xfail estricto, #641).
   - `domain/asistente/services.py`: 669 líneas (excepción con xfail estricto en `test_god_components.py`).
   - `domain/costeo/services.py`: 509 líneas (excepción con xfail estricto, #620).
   - `domain/cotizaciones/value_objects.py`: 470 líneas (excepción con xfail estricto, #641).
5. Cruces desde `infrastructure/`: la raíz de composición (`infrastructure/composicion`) puede importar todos los contextos, como dice la regla 6. `infrastructure/fastapi/asistente.py` importa `asistente` y `cotizaciones` (`adapters`, `application` y `domain`). Ninguna regla hoy lo prohíbe, porque la regla 5 permite a `infrastructure` importar cualquier capa.

## Reglas pendientes para tests/arquitectura

Ninguna se implementó todavía. Cada una va como su propio PR, en el orden de la lista, con su prueba antes que el cambio.

1. Regla 4 en `test_estructura.py`: exigir que ningún contexto de negocio importe a otro, salvo `catalogo`. Hoy vive en `test_dependencias.py`.
2. Regla 5 y 6 en `test_dependencias.py`: `infrastructure` no lo importa nadie salvo `main.py`, y `composicion` lo importa solo la raíz.
3. Regla de tamaño para `domain/`, con los cuatro archivos de la sección anterior como excepciones documentadas y con xfail estricto.
4. Regla para `infrastructure/fastapi/`: ningún router importa un contexto de negocio directamente sin pasar por `composicion`. Requiere decidir antes si `asistente.py` se mueve o se permite (ver la certeza 5); es una decisión de arquitectura, no de lote.
5. Regla de nombres de plantilla: que `precios` deje de ser xfail cuando queden cero archivos fuera de la plantilla.
