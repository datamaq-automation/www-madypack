# Estructura objetivo del backend (épica #586)

Documento de referencia. Lo verifica `backend/tests/arquitectura/test_estructura.py`: si cambia una ruta de aquí, cambia
el test. El plan de migración, por fases, está en `docs/plan-estructura-por-fases.md`.

Estado: **objetivo**, no realidad. Las rutas que aún no existen están marcadas como xfail en el test y se
desmarcan cuando cada fase las mueve. Las decisiones pendientes del dueño están en el plan (sección 2); aquí se
escribe la opción recomendada.

## Árbol

```
backend/src/
  catalogo/                    núcleo compartido: solo stdlib (decisión 1A)
  domain/                      dominio puro, por contexto
    asistente/
    costeo/
    cotizaciones/              fase 6 (hoy en cotizaciones/domain/)
    integracion_xubio/
    precios/
    presupuestos/
    remuneraciones/
  asistente/
    application/
    adapters/
  composicion/                 raíz de composición (decisión 2A)
    application/
    adapters/
  cotizaciones/
    application/
    adapters/
    infrastructure/
  presupuestador/
    costeo/{application,adapters}/
    integracion_xubio/{application,adapters}/
    precios/{application,adapters}/
    presupuestos/{application,adapters}/
```

## Qué va en cada capa

- **`domain/<contexto>/`**: reglas de negocio puras. Sin FastAPI, SQLite, SMTP, HTTP ni archivos. Sin importar
  `application`, `adapters` ni `infrastructure` de ningún contexto.
- **`<contexto>/application/`**: casos de uso y puertos (`Protocol`). Puede importar su dominio y `catalogo`. No
  importa `adapters` ni `infrastructure`, ni frameworks, ni otros contextos.
- **`<contexto>/adapters/`**: implementaciones de los puertos (base de datos, correo, HTTP, archivos, API). Puede usar
  frameworks. No importa otros contextos.
- **`<contexto>/infrastructure/`** (solo `cotizaciones`): arranque y cableado de la aplicación del contexto.
- **`catalogo/`**: solo biblioteca estándar y a sí mismo.
- **`composicion/`**: la única carpeta que puede importar `presupuestador`. Cablea los contextos entre sí. Nada
  importa `composicion`.

## Reglas de dependencia

1. `domain/<c>` importa solo stdlib, `catalogo` y `domain/<c>`.
2. `<c>/application` importa solo stdlib, `catalogo`, `domain/<c>` y su propia `application`.
3. `<c>/adapters` importa lo anterior, más frameworks y su propio `adapters`.
4. Ningún contexto importa a otro, salvo por `catalogo`. Excepción: `composicion`.
5. `cotizaciones` y `presupuestador` no se importan entre sí.
6. Nada importa `composicion` de forma estática.

Las reglas 1 a 3 se verifican en `test_estructura.py`. Las reglas 4 a 6 siguen en `test_dependencias.py` hasta la fase
final, cuando las reemplace este documento.

## Rutas obligatorias

Lista leída por `test_estructura.py`. Cada línea es una ruta relativa a `backend/`. Una ruta que no existe marca el test
como xfail; una que existe lo pasa.

- `src/catalogo/`
- `src/domain/asistente/`
- `src/domain/costeo/`
- `src/domain/cotizaciones/`
- `src/domain/integracion_xubio/`
- `src/domain/precios/`
- `src/domain/presupuestos/`
- `src/domain/remuneraciones/`
- `src/asistente/application/`
- `src/asistente/adapters/`
- `src/composicion/application/`
- `src/composicion/adapters/`
- `src/cotizaciones/application/`
- `src/cotizaciones/adapters/`
- `src/cotizaciones/infrastructure/`
- `src/presupuestador/costeo/application/`
- `src/presupuestador/costeo/adapters/`
- `src/presupuestador/integracion_xubio/application/`
- `src/presupuestador/integracion_xubio/adapters/`
- `src/presupuestador/precios/application/`
- `src/presupuestador/precios/adapters/`
- `src/presupuestador/presupuestos/application/`
- `src/presupuestador/presupuestos/adapters/`
