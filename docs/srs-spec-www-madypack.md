# SRS-SPECS: www-madypack — Single Source of Truth (SSOT) y especificación

Estado: borrador (29/11/2026). Plantilla: `datamaq-automation/spec/backend/srs-spec-backend-fastapi.md` (piloto:
xubio-replica). Este documento es la especificación del repo; **no repite reglas** que viven en otro doc: las
referencia. Las reglas de operación de la orquestación viven en `mady/CLAUDE.md` y `AGENTS.md`.

Cada requisito enlaza con su prueba o con su issue. Lo que no aplica se marca «no aplica».

## 1. Contexto estratégico y propuesta de valor

### 1.1. Foco y alcance

- Sitio público del catálogo de bolsas de papel de Madypack, y un cotizador que arma presupuestos.
- Costeo y precios internos: costo completo, capacidad normal, remuneraciones, margen y tarifa. **Nunca público**:
  ningún endpoint público expone costos, márgenes ni versiones de costos.
- Fuente de verdad de productos y precios: Xubio (ver `docs/uso-de-xubio-en-madypack.md`).
- Fuera de alcance: venta en línea, cobro y facturación (los hace Xubio).

### 1.2. Pilares de valor

1. Precio que cubre el costo completo y deja margen, con trazabilidad (versión de precios por cotización).
2. Cotización pública simple, sin exponer costos.
3. Catálogo y SKU alineados con las planillas y con Xubio, sin números inventados (lo pendiente queda pendiente).

### 1.3. Coordinación operativa y seguridad

- Operación: sesión orquestadora `mady` y sesiones hijas (una por repo), reglas en `mady/CLAUDE.md`.
- Seguridad: CSP en modo informe (`docs/csp-report-only-borrador.md`), instalador con hash (`deploy/LEEME.md`).
- Secretos: nunca por chat ni en el repo (memoria de operación, sin copiar aquí).

## 2. Modelo de negocio y gobernanza

- Modelo de negocio y decisiones del dueño: `docs/decisiones-abiertas-www-madypack.md` y
  `docs/gestion/decisiones-del-dueno.md` (en `mady`). No se duplican aquí.
- Gobernanza de agentes IA: no aplica a este repo (la orquestación vive en `mady`).

## 3. Especificación de requisitos de software

### 3.1. Requisitos funcionales (FR)

| ID | Requisito | Verificación |
|---|---|---|
| FR-01 | Ingesta validada: el lector de la planilla de producción y la lista de precios de Xubio validan el esquema y rechazan lo inválido (`ProduccionInvalida`, `ListaInvalida`). | `backend/tests/presupuestador/costeo/adaptadores/`, `backend/tests/presupuestador/precios/test_intercambio*.py` |
| FR-02 | Persistencia: valores de costo con historial y vigencia; rutas y costos por etapa como datos con vigencia; MySQL (PyMySQL) con migraciones versionadas. | `backend/tests/presupuestador/costeo/valores/`, #319 |
| FR-03 | Salida hacia Xubio con bandeja de salida: encolar idempotente por clave externa, reintentos con backoff, confirmación que purga el cuerpo. | `backend/tests/domain/test_bandeja_salida.py`, `docs/uso-de-xubio-en-madypack.md` |
| FR-04 | Control de acceso: el cotizador interno requiere autenticación; los endpoints públicos no devuelven costos, márgenes ni versiones internas. | `backend/tests/api/`, issue de seguridad vigente |
| FR-05 | Anti-abuso: límites de tasa y validación estricta de entradas en formularios públicos. | `backend/tests/api/` |
| FR-06 | Lista de intercambio v2 con SKU propio (`<modelo><M|B><080|100><sufijo>`), sufijos SML, CML, SMI, CMI, hash sobre `{codigo, precio}` ordenados. | #301, #318, #321 |
| FR-07 | Correspondencia combinación pública → SKU: 88 combinaciones, modelo explícito por medida, gramaje observado (51) o 100 g por decisión del dueño. | #324, #325, #326 |
| FR-08 | Costo por variante: manijas e impresión se suman solo si la variante los lleva; sin costo cargado, pendiente. | #327 |
| FR-09 | Ruta por defecto por combinación (R1, R7, R2, R6) y costo de la bolsa desde su ruta; pendiente si falta una etapa. | #320 |
| FR-10 | Gastos desde Xubio: traducción del asiento contable con el contrato confirmado; el código DEBE/HABER se configura, nunca se adivina. | #323 (cliente HTTP pendiente de endpoint) |

### 3.2. Requisitos no funcionales (NFR)

| ID | Requisito | Estado |
|---|---|---|
| NFR-01 | Latencia p95 de lectura | Pendiente: el objetivo lo fija el dueño. No se inventa. |
| NFR-02 | Concurrencia y throughput | Pendiente: volumen esperado no definido. |
| NFR-03 | Disponibilidad | Pendiente: SLA no definido. Hoy hay un solo servidor (DonWeb). |
| NFR-04 | Cifrado en tránsito (TLS) y en reposo para datos sensibles; secretos por variables de entorno, `.env` fuera de git. | Vigente: verificación en `deploy/` y `backend/tests/test_config.py`. |
| NFR-05 | Conformidad arquitectónica: dependencias entre capas en cada PR. | `backend/tests/arquitectura/test_dependencias.py` en `./scripts/ci.sh`. |
| NFR-06 | Calidad: lint, tipos estrictos (mypy), pruebas con cobertura mínima y CI local en verde antes de cada PR. | `scripts/ci.sh` |
| NFR-07 | Tamaño de PR: menos de 400 líneas cambiadas. | `AGENTS.md` |

Referencias de arquitectura: `docs/arquitectura-ddd.md`. Stack: FastAPI, Jinja2, YAML, pytest, ruff, mypy,
pydantic-settings, SQLite en pruebas, PyMySQL en producción (ver `AGENTS.md`).

## 4. Stack, arquitectura y convenciones

- Arquitectura por contextos acotados y capas (`domain`, `application`, `adapters`, `infrastructure`): ver
  `docs/arquitectura-ddd.md`. Los contextos del costeo y precios viven en `backend/src/presupuestador/`.
- Dependencias entre capas: el dominio importa solo la biblioteca estándar y sus propios contextos. Lo verifica
  `backend/tests/arquitectura/test_dependencias.py` en cada CI.
- Puertos (`Protocol`) con adaptadores en memoria y SQL; la lógica no depende del adaptador.
- Convenciones de código, commits y ramas: `AGENTS.md` del repo y `mady/CLAUDE.md` (no se repiten aquí).
- Plantilla de directorios canónica (Screaming DDD de la plantilla spec): **no aplica** como está escrita; este repo
  usa los contextos de `docs/arquitectura-ddd.md`. Lo que aplique de la plantilla lo decide la orquestadora cuando
  xubio-replica entregue su diagnóstico.

## 5. Calidad y verificación

- Matriz de verificación: `scripts/ci.sh`, en orden: instalación de dependencias con hashes, shellcheck, ruff
  (lint y formato), mypy estricto, pytest con cobertura y umbral mínimo de `pyproject.toml`. El resultado se reporta
  como corrido, no como esperado.
- Trazabilidad: cada PR lista cambios, verificación, riesgos y rollback (plantilla de PR del repo).
- Tamaño de PR: menos de 400 líneas; lo mayor se parte en PRs apilados (`AGENTS.md`).
- Pruebas de arquitectura y de diseño limpio: `backend/tests/arquitectura/`. Las 11 baterías de la plantilla spec
  no se copian: se adoptan según el diagnóstico de xubio-replica (pendiente).
