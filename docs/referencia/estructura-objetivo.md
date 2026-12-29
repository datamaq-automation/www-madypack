# Estructura objetivo del backend (épica #586)

Capas, carpetas y nombres de `src/`. Contextos, límites entre ellos y desvíos conocidos:
[arquitectura-ddd.md](arquitectura-ddd.md). La lista de rutas del final la lee
`tests/unit/arquitectura/test_estructura.py`: si cambia una ruta de aquí, cambia el test.

Decisión del dueño (12/12/2026): `www-madypack` adopta la estructura de la plantilla
(`datamaq-automation/spec/backend/srs-spec-backend-fastapi.md`, sección 4.3): cuatro capas bajo `src/`, con cada
bounded context dentro de cada capa.

Estado: **implementado**; revisado contra el código el 29/12/2026.

## Plantilla de 4 círculos (vigente desde 16/12/2026)

Fuente: el plan de reestructuración en 4 círculos, aprobado por el dueño, que está en el repo padre. El validador es
`tests/test_architecture.py`: cada regla tiene una línea base de desvíos que solo puede achicarse.

### Árbol por círculo

- **domain/<contexto>/** (círculo 1): `entities.py`, `value_objects.py`, `services.py`, `ports.py`, `events.py`, `exceptions.py`.
  `ports.py` unifica las interfaces de persistencia (`{Entidad}Repository`) y servicios externos (`{Servicio}Gateway`).
  Un archivo que supera 400 líneas pasa a carpeta del mismo nombre (`services.py` → `services/`), con `__init__.py`
  vacío y archivos por tema. Esas carpetas no admiten subcarpetas.
- **application/<contexto>/** (círculo 2): `use_cases/` (`{X}UseCase`, con método `execute`), `dtos/`
  (`{X}Request` y `{X}Response`), y `mappers/`.
- **adapters/<contexto>/** (círculo 3): `controllers/` (`{X}Controller`), `presenters/` (`{X}Presenter`, opcional),
  `gateways/` (`{Tecnologia}{Servicio}Gateway`, por ejemplo `SmtpCorreoGateway`). Sin frameworks
  web, salvo los gateways (ver la regla de frameworks abajo).
- **infrastructure/** (círculo 4): `fastapi/` (`app.py`, `routers/`, `dependencies/`), `{driver}/models/`,
  `{driver}/repositories/` (`sqlite/` y `mysql/`), `composicion/`, `cli/`, `plantillas/` y `settings/`.
- **tests/**: `unit/`, `integration/`, `e2e/`, `docs/`, `scripts/`, `deploy/`, `frontend/` y `test_architecture.py`.
  `tests/__init__.py` vacío.

### Reglas de dependencia

1. `domain/<c>` importa solo stdlib, `compartido` y `domain/<c>`.
2. `application/<c>` no importa `adapters`, `infrastructure` ni frameworks.
3. `adapters/<c>` no importa `infrastructure`.
4. Frameworks (`fastapi`, `starlette`, `sqlite3`, `httpx`) solo en `infrastructure/` y en `adapters/<c>/gateways/`.
5. Un contexto de negocio no importa a otro, salvo `compartido`.
6. Los puertos no se definen en `application/`: viven en `domain/<c>/ports.py`.
7. Tiempo, espera, logging y secretos entran por puertos inyectados (`Reloj`, `Espera`, `GeneradorDeIds`). Las
   conexiones se arman solo en `infrastructure/fastapi/dependencies/`. **Hoy se cumple en
   parte:** la fecha entra por `RelojGateway`; la espera, los cronómetros y el logging no. En `application/`,
   `test_reglas_application.py` cuida la fecha y no deja sumar esperas ni cronómetros. Las conexiones se abren en los
   repositorios de `infrastructure/` y en los comandos de `cli/`. Detalle: arquitectura-ddd.md, sección 6.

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

Las únicas de capas son los puentes de `src/infrastructure/operacion/`, que llaman a los comandos nuevos desde las tareas
ya instaladas en el servidor (#306). Se retiran cuando esas tareas usen la ruta nueva. Las demás excepciones, con su
motivo y su issue, están en `tests/excepciones.py`.

## Árbol

```
src/
  main.py                          entrypoint ASGI (`app = create_app()`)
  domain/                          CÍRCULO 1: dominio puro, un bounded context por carpeta
    compartido/                    núcleo compartido (decisión M1)
    asistente/                     incluye services/ (dialogo + 14 módulos puros)
    avisos/                        aviso de fallas del servidor por Telegram
    cotizaciones/
    costeo/
    precios/
    presupuestos/
    remuneraciones/
  application/                     CÍRCULO 2: casos de uso, dtos y mappers, por bounded context
    asistente/
    avisos/
    cotizaciones/
    costeo/
    precios/
  adapters/                        CÍRCULO 3: implementaciones de puertos, por bounded context
    asistente/
    avisos/
    catalogo/                      adaptador del núcleo compartido
    cotizaciones/
    costeo/
    precios/
  infrastructure/                  CÍRCULO 4: frameworks y drivers
    fastapi/                       app.py, routers/, dependencies/
    sqlite/                        models/ y repositories/
    mysql/                         repositories/
    settings/                      config.py (Ajustes), logger.py
    cli/                           comandos de respaldo, exportes, purga, sitio y correo
    composicion/                   raíz de composición (decisión M2)
    plantillas/                    entorno Jinja2 único, sitio.py y paginas_internas.py
    operacion/                     puentes temporales (#306)
```

Las subcarpetas `use_cases/`, `dtos/`, `mappers/`, `gateways/`, `controllers/` y `presenters/` ya están adoptadas
y validadas por `test_estructura.py` y `test_architecture.py`.

## Histórico: la mudanza de diciembre de 2026 (#125)

El código pasó de `backend/src` a `src/` y de paquetes por contexto a cuatro capas. Terminó: los planes, lotes y tablas de
mapeo quedaron en el historial de git de este archivo. Decisiones de entonces que explican el código de hoy:

- **Núcleo compartido.** `catalogo` pasó a `domain/compartido`; en `adapters/` conserva el nombre `catalogo`.
- **`presupuestador` dejó de existir.** Era un grupo de contextos: hoy son `costeo`, `precios` y `presupuestos`.
- **Composición.** Vive en `infrastructure/composicion/` porque conecta adaptadores con la configuración.
- **Imports con prefijo `src.`** Al principio se había descartado; hoy todo el código los usa.
- **`__init__.py` vacíos** y archivos de hasta 400 líneas: rigen y los cuidan las pruebas.

## Rutas obligatorias

Lista leída por `test_estructura.py`. Cada línea es una ruta relativa a la raíz del repo. Una ruta que no existe marca el test
como xfail; una que existe lo pasa.

- `src/main.py`
- `src/domain/compartido/`
- `src/domain/asistente/`
- `src/domain/cotizaciones/`
- `src/domain/costeo/`
- `src/domain/precios/`
- `src/domain/presupuestos/`
- `src/domain/remuneraciones/`
- `src/application/asistente/`
- `src/application/cotizaciones/`
- `src/application/costeo/`
- `src/application/precios/`
- `src/adapters/asistente/`
- `src/adapters/cotizaciones/`
- `src/adapters/costeo/`
- `src/adapters/precios/`
- `src/infrastructure/fastapi/`
- `src/infrastructure/fastapi/routers/`
- `src/infrastructure/sqlite/`
- `src/infrastructure/settings/config.py`
- `src/infrastructure/settings/logger.py`
- `src/infrastructure/cli/`
- `src/infrastructure/composicion/`
- `tests/`
- `public/`
