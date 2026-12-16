# Estructura objetivo del backend (épica #586)

Documento de referencia. Lo verifica `tests/arquitectura/test_estructura.py`: si cambia una ruta de aquí,
cambia el test. El plan de migración, por contexto y con un PR por fase, está en `docs/plan-estructura-por-fases.md`.

Decisión del dueño (12/12/2026): `www-madypack` adopta la estructura de la plantilla
(`datamaq-automation/spec/backend/srs-spec-backend-fastapi.md`, sección 4.3): cuatro capas bajo `src/`, con cada
bounded context dentro de cada capa.

Estado: **implementado** (`src/`, `tests/`, `public/` en la raíz).

## Plantilla de 4 círculos (vigente desde 16/12/2026)

Fuente: `docs/arquitectura/plan-reestructuracion-4-circulos.md` (aprobado por el dueño). El validador es
`tests/test_architecture.py`: cada regla tiene una línea base de desvíos que solo puede achicarse. Esta sección
reemplaza el árbol de abajo en lo que toca a los puertos (que ya no viven en `application/`).

### Árbol por círculo

- **domain/<contexto>/** (círculo 1): `entities.py`, `value_objects.py`, `services.py`, `repositories.py`,
  `ports.py`, `events.py`, `exceptions.py`. `repositories.py` tiene las interfaces de persistencia
  (`{Entidad}Repository`); `ports.py`, las de servicios externos (`{Servicio}Gateway`: correo, Xubio, Chatwoot,
  Turnstile, reloj, generador de ids).
  Un archivo que supera 400 líneas pasa a carpeta del mismo nombre (`services.py` → `services/`), con `__init__.py`
  vacío y archivos por tema. Esas carpetas no admiten subcarpetas.
- **application/<contexto>/** (círculo 2): `use_cases/` (`{X}UseCase`, con método `execute`), `dtos/`
  (`{X}Request` y `{X}Response`, en Pydantic) y `mappers/` (`{Entidad}Mapper`, opcional).
- **adapters/<contexto>/** (círculo 3): `controllers/` (`{X}Controller`), `presenters/` (`{X}Presenter`, opcional),
  `gateways/` (`{Tecnologia}{Servicio}Gateway`, por ejemplo `SmtpCorreoGateway`) y `view_models/`. Sin frameworks
  web, salvo los gateways (ver la regla de frameworks abajo).
- **infrastructure/** (círculo 4): `fastapi/routers/`, `fastapi/dependencies.py` (o `dependencies/`, con un archivo
  por contexto), `{driver}/models/`, `{driver}/repositories/` (por ejemplo `sqlite/` o `mysql/`) y `settings/`.
- **tests/**: `unit/` (domain y use_cases), `integration/` (SQLite, gateways, migraciones), `e2e/` (endpoints) y
  `test_architecture.py`. `tests/__init__.py` vacío.

### Reglas de dependencia

1. `domain/<c>` importa solo stdlib, `catalogo` y `domain/<c>`.
2. `application/<c>` no importa `adapters`, `infrastructure` ni frameworks.
3. `adapters/<c>` no importa `infrastructure`.
4. Frameworks (`fastapi`, `starlette`, `sqlite3`, `httpx`) solo en `infrastructure/` y en `adapters/<c>/gateways/`.
5. Un contexto de negocio no importa a otro, salvo `catalogo`.
6. Los puertos no se definen en `application/`: viven en `domain/<c>/repositories.py` o `domain/<c>/ports.py`.
7. Tiempo, espera, logging y secretos entran por puertos inyectados (`Reloj`, `Espera`, `GeneradorDeIds`). Las
   conexiones se arman solo en `infrastructure/fastapi/dependencies.py`.

### Convenciones

- Los casos de uso se llaman `{X}UseCase` y exponen `execute` (en inglés, aunque el dominio sea en español).
- Mappers y presenters son opcionales: existen solo si transforman algo (conversión, cálculo, armado de texto o
  HTML, ocultar datos). Si es una copia directa, el caso de uso devuelve su `{X}Response` y el router lo entrega
  tal cual. El validador controla el nombre y la pureza de los que existan, pero no exige que haya uno por caso de uso.
- Pydantic se permite en `application/` (DTOs) y se declara en `requirements.in`. Esa declaración se hace en la fase
  2, junto con la regeneración de `requirements.txt` con hashes.
- Los renombres se hacen con `git mv`, para que cuenten como movimiento.
- Un PR tiene menos de 400 líneas cambiadas, y deja `./scripts/ci.sh` en verde.

### Excepciones declaradas

El validador no las evalúa:

- `infrastructure/operacion/`: scripts programados (decisión del dueño).
- `application/asistente/gateways/`: los 14 módulos de cálculo (`cfg`, `dcg`, `espectro`, `habla`, `hmm`,
  `ir_booleano`, `ir_grafos`, `ir_vectorial`, `morfologia`, `ngrams`, `pcfg_evaluacion`, `segmentacion`, `sintesis`,
  `traza`). Deuda declarada.
- `tests/frontend/` y `tests/deploy/`: carpetas extra declaradas.

## Árbol

```
src/
  main.py                          entrypoint ASGI (`app = create_app()`)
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
    fastapi/                       app.py, routers/, endurecimiento.py, ip_cliente.py
    sqlite/                        persistencia SQLite (sqlite.py, esquema.py, asistente.py)
    settings/                      config.py (Ajustes), logger.py
    operacion/                     comandos de respaldo, exportes, purga y correo (decisión M3)
    composicion/                   raíz de composición (decisión M2)
```

Las subcarpetas `use_cases/`, `dtos/`, `mappers/`, `gateways/`, `controllers/` y `view_models/` ya están adoptadas
y validadas por `test_estructura.py`.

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
- `src/main.py`
- `src/domain/precios/`
- `src/domain/presupuestos/`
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
- `src/infrastructure/fastapi/routers/`
- `src/infrastructure/sqlite/`
- `src/infrastructure/settings/config.py`
- `src/infrastructure/settings/logger.py`
- `src/infrastructure/operacion/`
- `src/infrastructure/composicion/`
- `tests/`
- `public/`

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

## Orden de los lotes del renombre (decisión de la orquestadora, 12/12/2026)

Renombre del código de `backend/src/` para cumplir la plantilla (`use_cases`, `dtos`, `view_models`, `presenters`,
`gateways`, `controllers`, `repositories`, `models`, `events.py`). La división de archivos grandes queda al final, después
de este renombre. Cada lote: PR menor a 400 líneas, contra `develop`, con `./scripts/ci.sh` completo y merge autorizado
por el dueño.

- **L1 asistente.** Primero, por ser el de menor impacto.
- **L2 precios.**
- **L3 costeo.**
- **L4 gateways de cotizaciones.**
- **L5 API y persistencia de cotizaciones.**
- **L6 núcleo de `application/cotizaciones`.** Al final, porque es el que más depende de los anteriores.

## Mapeo de application/ y adapters/ a la plantilla (análisis de impacto, solo lectura)

Destino relativo a `backend/src/`. Un archivo que se parte en dos destinos va en dos filas.

| Origen | Destino | Motivo |
|---|---|---|
| `application/cotizaciones/registrar_cotizacion.py`, `reenviar_pendientes.py`, `estimar_valor.py`, `clics_whatsapp.py`, `clientes_presupuestos.py` | `application/cotizaciones/use_cases/` | Casos de uso: una acción del usuario o de un proceso. |
| `application/cotizaciones/modelos.py` | `application/cotizaciones/dtos/` | Estructuras de transporte, sin lógica. |
| `application/cotizaciones/presentacion.py` | `adapters/cotizaciones/view_models/` | Forma de presentar datos al cliente HTTP o a la plantilla. |
| `application/cotizaciones/mensajes.py` | `adapters/cotizaciones/presenters/` | Textos y formato de salida. |
| `application/cotizaciones/estrategias.py` | `domain/cotizaciones/services.py` | Funciones puras de cálculo, sin estado ni E/S. |
| `application/cotizaciones/puertos.py` (persistencia) | `domain/cotizaciones/repositories.py` | Puertos de almacenamiento del dominio. |
| `application/cotizaciones/puertos.py` (resto) | `application/cotizaciones/gateways/` | Puertos a servicios externos. |
| `application/asistente/conversar.py` | `application/asistente/use_cases/` | Caso de uso. |
| `application/asistente/puertos.py` | `domain/asistente/repositories.py` | Puertos de persistencia. |
| `application/costeo/costo_de_combinacion.py`, `ruta_de_combinacion.py` | `domain/costeo/services.py` | Funciones puras de costeo. |
| `application/precios/precios_costo_mas_margen.py`, `lista_intercambio.py`, `valores_de_lista.py` | `application/precios/use_cases/` | Casos de uso de precios. |
| `adapters/cotizaciones/persistencia/sqlite.py` | `infrastructure/orm/repositories/` | Implementación de persistencia. |
| `adapters/cotizaciones/persistencia/esquema.py` | `infrastructure/orm/models/` | Esquema de tablas. |
| `adapters/cotizaciones/api/rutas.py` | `adapters/cotizaciones/controllers/` (lógica) y `infrastructure/fastapi/routers/` (declaración) | Separa la lógica de la declaración del framework. |
| `adapters/api/endurecimiento.py`, `ip_cliente.py` | `infrastructure/fastapi/` | Dependen de FastAPI. |
| `adapters/xubio/*`, `adapters/cotizaciones/correo/smtp.py`, `precios/*` (cliente, correspondencia, sin_precios), `bandeja/memoria.py`, `verificacion/turnstile.py`, `resenas/google_places.py` | `gateways/` | Adaptadores a servicios externos. |
| JSON de datos y `parametros_precios` | `infrastructure/settings/` | Datos y configuración, no lógica. |

## Tests que leen rutas y hay que actualizar en cada lote

Cada lote actualiza en el mismo PR las pruebas que leen rutas o nombres que cambian:

- Archivo `tests/arquitectura/test_clean_design.py`: las claves tienen la forma `adapters/...:Clase.metodo`.
- Archivo `tests/arquitectura/test_estructura.py`: hace `rglob` sobre las carpetas y lee este documento.
- Archivo `tests/presupuestador/costeo/valores/test_esquema_produccion.py` y `tests/presupuestador/costeo/valores/test_importador_produccion_sql.py`: leen `adapters/costeo/migraciones_sql`. Si el renombre mueve el módulo que carga esos SQL, hay que actualizar estas rutas en el mismo lote.
