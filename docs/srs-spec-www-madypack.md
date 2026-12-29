# SRS-SPECS: www-madypack — Single Source of Truth (SSOT) & Especificación del Sistema

> **Documento:** `docs/srs-spec-www-madypack.md`  
> **Versión:** `2.1.0`  
> **Estado:** `En revisión (alineado a plantilla srs-spec-backend-fastapi.md y auditado)`  
> **Fecha:** `2026-12-21`  
> **Autor(es):** `Equipo Madypack / Sesión www-madypack`  
> **Repositorio / Módulo:** `datamaq-automation/www-madypack` (`src/` + `public/` + `static/`)

Glosario de costo, margen y precio: [costo-completo.md](referencia/costo-completo.md) y [uso-de-xubio-en-madypack.md](referencia/uso-de-xubio-en-madypack.md).  
Auditoría técnica contra la plantilla oficial y backlog de brechas: [auditoria-srs-spec.md](referencia/auditoria-srs-spec.md).  
Este documento consolida la especificación del sistema; **no duplica** reglas que viven en `AGENTS.md`, `docs/referencia/estructura-objetivo.md`, `docs/referencia/arquitectura-ddd.md` ni `docs/referencia/contrato-api.md`, sino que las referencia.

---

## 1. Contexto Estratégico & Propuesta de Valor

### 1.1. Foco Estratégico & Alcance
* **Mercado Objetivo:** Comercio B2B y B2C de bolsas de papel kraft y blancas (El Maizal / Madypack) en Argentina.
* **Buyer Persona (Decisor / Cliente Ideal):** Comercios, marcas gastronómicas, indumentaria y distribuidores que solicitan presupuestos de bolsas de papel por volumen y medida.
* **User Persona (Operador / Usuario Final):**
  * Público externo: visitante del sitio que consulta el catálogo, interactúa con el asistente y envía solicitudes de cotización.
  * Operador interno: equipo comercial y dirección de Madypack que gestiona costeo, rutas, listas de precios, márgenes y sincronización con Xubio.
* **Alcance Geográfico & Modalidad:** Sitio público estático (`public/`, `static/`) + backend FastAPI (`src/`) desplegado en VPS con despliegue manual (`scripts/desplegar-produccion.sh`, `scripts/desplegar-staging.sh`).
* **Fuera de Alcance (*Out of Scope*):** Venta en línea, cobro, pasarela de pagos y facturación electrónica (los resuelve Xubio; ver `docs/referencia/uso-de-xubio-en-madypack.md`).

### 1.2. Pilares de Valor de la Solución
| Pilar | Enfoque | Implementación en este Sistema |
| :--- | :--- | :--- |
| **1. Activos & Entorno Operativo** | Planillas de producción, listas de precios e integración con Xubio y Chatwoot. | Importadores validados (`costeo`, `precios`), puertos hacia Xubio (`bandeja_salida`), base SQLite operativa y MySQL (`PyMySQL`) para costeo. |
| **2. Software & Lógica de Negocio** | Motor de costos aislado, cotizador público y asistente conversacional. | Backend FastAPI en 4 círculos (`src/domain`, `src/application`, `src/adapters`, `src/infrastructure`) + sitio estático sin build (`public/`, `static/`). |
| **3. Impacto Económico & ROI** | Precios basados en costo completo + margen con trazabilidad sin exponer información sensible. | Registro de `version_precios` por cotización; endpoints públicos verificados sin costos ni márgenes (`tests/integration/api/test_publico_sin_costos.py`). |

### 1.3. Coordinación Operativa, Roles & Seguridad
* **Liderazgo Técnico / Responsable:** Dueño del proyecto y sesión orquestadora `mady` (`mady/CLAUDE.md` y `AGENTS.md`).
* **Ventanas Operativas & Disponibilidad:** Despliegues estrictamente manuales; respaldos y verificación de base de datos vía scripts de `src/infrastructure/cli/`. Horarios de soporte y ventanas de mantenimiento formales: *supuesto, pendiente de confirmación del dueño*.
* **Habilitaciones, Normativas & Seguridad:**
  * Trazabilidad y confidencialidad alineadas con ISO 27001 / 9001 (`AGENTS.md`): costos, márgenes y datos de clientes de planillas nunca entran al repo ni a endpoints públicos.
  * Cabeceras de seguridad, CSP en modo informe (`docs/referencia/csp-report-only-borrador.md`), verificación antibots Turnstile (`docs/guias/activacion-turnstile.md`), límite de cuerpo (`413`) y tasa (`429`).
  * Secretos aislados fuera de git (`.env` y YAML de costos con permisos `0600`).

---

## 2. Modelo de Negocio Canvas (BMC de 9 Bloques) & Gobernanza

### 2.1. Matriz del Business Model Canvas
Las decisiones de negocio y del dueño viven en `docs/referencia/uso-de-xubio-en-madypack.md`, `docs/referencia/contrato-api.md` y en el repositorio orquestador (`mady`).

| Bloque Canvas | Definición Estratégica | Componentes Clave en el Software |
| :--- | :--- | :--- |
| **1. Socios Clave (KP)** | Xubio (ERP/facturación/listas), Chatwoot (atención), Cloudflare Turnstile, Google Places. | Gateways en `src/adapters/cotizaciones/gateways/` y `src/adapters/asistente/gateways/`. |
| **2. Actividades Clave (KA)** | Captación de cotizaciones, cálculo de costo completo/tarifas y derivación comercial. | Casos de uso en `src/application/cotizaciones/`, `costeo/`, `precios/`, `asistente/`. |
| **3. Recursos Clave (KR)** | Catálogo de medidas/combinaciones, reglas de costeo, rutas productivas y base operativa. | `src/domain/compartido/`, `costeo/`, `precios/`, `remuneraciones/` y `data/catalogo.yaml`. |
| **4. Propuesta de Valor (VP)** | Cotización pública simple sin exponer costos + precios internos trazables. | `POST /api/cotizaciones`, asistente conversacional y generador de lista de intercambio v2. |
| **5. Relación con Clientes (CR)** | Confirmación por correo, widget de asistente y derivación a WhatsApp/Chatwoot. | `Smtp` gateway, `chatwoot_http.py`, `agent_bot_http.py` y `templates/correos/`. |
| **6. Canales de Distribución (CH)** | Web estática (`public/index.html`) y API REST/WebSocket FastAPI. | `src/infrastructure/fastapi/routers/cotizaciones.py`, `routers/asistente/` y `app.py`. |
| **7. Segmentos de Clientes (CS)** | Público general (cotización/asistente) y operación interna (CLI/costeo/precios). | Endpoints públicos vs. scripts y CLI de `src/infrastructure/cli/` y `composicion/`. |
| **8. Estructura de Costos (CS)** | VPS único, almacenamiento R2 para respaldos y operación de SMTP/Xubio. | `src/infrastructure/cli/respaldar_base.py`, `subir_respaldo_r2.py`. |
| **9. Fuentes de Ingresos (RS)** | Venta offline / facturada en Xubio a partir de cotizaciones aprobadas. | Bandeja de salida hacia Xubio (`src/domain/cotizaciones/`). |

### 2.2. Organigrama Operativo / Gobernanza de Agentes IA
* **Sesión orquestadora (`mady`):** Gobernanza multi-repo, priorización y resolución de decisiones de negocio (`mady/CLAUDE.md`).
* **Sesión `www-madypack` (reglas en `AGENTS.md`):**
  * **Dominio y Aplicación:** Supervisión de `src/domain/` y `src/application/` sin dependencias de frameworks ni mezcla de márgenes (`tests/unit/arquitectura/test_margenes_no_se_mezclan.py`).
  * **Integraciones y API:** Contratos públicos en `docs/referencia/contrato-api.md`, routers delgados y verificación de no exposición de costos.
  * **Persistencia y Operación:** SQLite operativo, MySQL de costeo, retención/purga y respaldos en `src/infrastructure/cli/`.
  * **QA y Guantelete:** Validación continua con `./scripts/ci.sh` (`shellcheck`, `ruff`, `mypy --strict`, `pytest` aislado, `eslint`, `htmlhint`) y `tests/test_architecture.py`.

### 2.3. Escalera de Valor / Modelo de Conversión
* **Nivel de Entrada (*Lead Magnet* / Autoservicio Público):** Consulta del catálogo de medidas y estimación/solicitud de presupuesto vía formulario web y asistente conversacional (`public/index.html`, `POST /api/cotizaciones`). *Clasificación comercial exacta de niveles: supuesto, pendiente de confirmación del dueño.*
* **Servicio Core (*Core Offering*):** Cotización formal B2B/B2C calculada sobre costo completo + margen, seguimiento comercial y facturación offline en Xubio.
* **Nivel Avanzado / Retención:** Recompra recurrente y actualización de listas de precios sincronizadas con Xubio (`lista_intercambio.py`). *Programas formales de fidelización o SLAs diferenciados: supuesto, pendiente de confirmación del dueño.*

---

## 3. Especificación de Requisitos de Software (SRS)

### 3.1. Requisitos Funcionales (FR)
| ID | Requisito | Verificación |
| :--- | :--- | :--- |
| **FR-01** | **Ingesta y Validación:** El lector de la planilla de producción y la lista de precios de Xubio validan el esquema y rechazan lo inválido (`ProduccionInvalida`, `ListaInvalida`). | `tests/unit/presupuestador/costeo/`, `tests/unit/presupuestador/precios/` |
| **FR-02** | **Persistencia Transaccional:** Cotizaciones y estado del asistente en SQLite (`src/infrastructure/sqlite/`); valores de costo con historial, vigencia y rutas en MySQL (`PyMySQL`) con migraciones SQL versionadas (`src/adapters/costeo/migraciones_sql/`). | `tests/integration/adapters/test_sqlite*.py`, `tests/unit/presupuestador/costeo/` |
| **FR-03** | **Salida hacia Xubio y Notificaciones:** Bandeja de salida idempotente por clave externa, reintentos con backoff exponencial (`60s × 2^n`, tope `6h`, máx. 8 intentos), confirmación que purga el cuerpo, y envío SMTP / Chatwoot. | `tests/unit/application/test_envio_reintento.py`, `tests/integration/adapters/test_correo_smtp.py` |
| **FR-04** | **Control de Acceso y Confidencialidad:** Ningún endpoint público devuelve costos, márgenes ni versiones internas; los endpoints internos/webhooks validan firma/token según contrato. | `tests/integration/api/test_publico_sin_costos.py`, `tests/integration/api/test_superficie_publica.py` |
| **FR-05** | **Seguridad y Anti-Abuso:** Límite de tamaño de cuerpo (`413`), rate limiting (`429`), verificación Turnstile, cabeceras de seguridad y sanitización estricta de entradas. | `tests/integration/api/test_endurecimiento.py`, `tests/integration/adapters/test_turnstile.py` |
| **FR-06** | **Lista de Intercambio v2 (SKU):** Generación de SKU propio (`<modelo><M\|B><080\|100><sufijo>`), sufijos `SML`, `CML`, `SMI`, `CMI`, hash sobre `{codigo, precio}` ordenados. | `src/application/precios/use_cases/lista_intercambio.py`, `tests/e2e/test_hito_lista_tarifa.py` |
| **FR-07** | **Correspondencia Combinación → SKU y Costeo por Variante/Ruta:** Mapeo explícito por medida (`_ANCHO_REAL_MM`), gramaje, manijas/impresión y rutas por defecto (`R1`, `R7`, `R2`, `R6`). | `src/application/costeo/use_cases/`, `tests/e2e/test_hito_rutas_sku.py` |
| **FR-08** | **Retención y Supresión de Datos Personales:** Purga automática según `RETENCION_COTIZACIONES_MESES` (12 meses por defecto) y vaciado de hash de IP a los 90 días; supresión a pedido. | `src/infrastructure/cli/retencion.py`, `purga.py`, `suprimir.py`, `tests/integration/infrastructure/test_retencion*.py` |

### 3.2. Requisitos No Funcionales (NFR)
| ID | Requisito | Estado / Verificación |
| :--- | :--- | :--- |
| **NFR-01** | **Latencia p95 en lecturas** | *Supuesto, pendiente de confirmación del dueño* (no se infiere umbral). |
| **NFR-02** | **Concurrencia & Throughput** | Pruebas de concurrencia SQLite y API en `tests/integration/concurrencia/` y `tests/integration/api/test_concurrencia.py`. Volumen objetivo: *supuesto, pendiente de confirmación del dueño*. |
| **NFR-03** | **Disponibilidad & Resiliencia** | SLA objetivo: *supuesto, pendiente de confirmación del dueño* (VPS único). Respaldos automatizados y verificación en `src/infrastructure/cli/`. |
| **NFR-04** | **Seguridad y Cifrado** | TLS en producción, `.env` fuera de git, YAML de costos con permisos `0600` (`tests/unit/test_parametros_no_versionados.py`, `tests/unit/test_config.py`). |
| **NFR-05** | **Conformidad Arquitectónica** | 100% de cumplimiento en `tests/test_architecture.py` (línea base decreciente) y `tests/unit/arquitectura/`. |
| **NFR-06** | **Calidad, Cobertura y Aislamiento** | `./scripts/ci.sh` en verde: `shellcheck`, `ruff`, `mypy --strict`, `pytest` con `env -i` y cobertura >= `93%` (`pyproject.toml`, `tests/unit/test_umbral_cobertura.py`), `eslint` y `htmlhint`. |
| **NFR-07** | **Tamaño de PR** | Menos de 500 líneas cambiadas para merge automático a `develop` (`AGENTS.md`). |

---

## 4. Stack Tecnológico, Arquitectura Limpia & Convenciones

### 4.1. Stack Tecnológico Base
* **Lenguaje:** Python 3.12+ (`pyproject.toml`: `requires-python = ">=3.12"`).
* **Arquitectura:** Clean Architecture de 4 Círculos + Bounded Contexts (`docs/referencia/estructura-objetivo.md`).
* **Framework Web:** FastAPI + Uvicorn (REST y WebSockets para asistente).
* **Validación & Configuración:** Pydantic v2 y `pydantic-settings` (`Ajustes(BaseSettings)` en `src/infrastructure/settings/config.py` con `hide_input_in_errors=True`).
* **Logging Centralizado:** `src/infrastructure/settings/logger.py` con `FiltroRequestId`, `FiltroPollingAsistente` y enmascaramiento de tokens de webhook.
* **Persistencia:** SQLite (`sqlite3`, `src/infrastructure/sqlite/`) y MySQL (`PyMySQL`, `src/infrastructure/mysql/` y `src/adapters/costeo/`).
* **Generación Estática:** Jinja2 + YAML (`data/`) exclusivamente en build/operación para `public/index.html` y `public/politica-de-privacidad.html`.
* **Frontend sin build:** CSS plano en `static/css/` y módulos ES en `static/js/` verificados con `eslint`, `htmlhint` y `node --test`.
* **Testing & Calidad:** Pytest (`pytest-xdist`, `pytest-cov`, `httpx`), Ruff (`E, F, I, B, UP, SIM, RUF`), Mypy (`strict = true`), Shellcheck.

### 4.2. Estructura de Directorios (4 Círculos)
El árbol completo y las decisiones de la mudanza que siguen explicando el código se documentan en `docs/referencia/estructura-objetivo.md`; el árbol se verifica en `tests/unit/arquitectura/test_estructura.py` y `tests/test_architecture.py`:

* **Círculo 1 — `src/domain/`:** Contextos `compartido` (núcleo compartido), `asistente` (incluye `services/`), `avisos`, `costeo`, `cotizaciones`, `precios`, `presupuestos`, `remuneraciones`. Contienen `entities.py`, `value_objects.py`, `services.py`/`services/`, `ports.py`, `events.py`, `exceptions.py`.
* **Círculo 2 — `src/application/`:** Contextos `asistente`, `avisos`, `costeo`, `cotizaciones`, `precios`, con `use_cases/`, `dtos/` y `mappers/`.
* **Círculo 3 — `src/adapters/`:** Contextos `asistente`, `avisos`, `catalogo` (adaptador de `compartido`), `costeo`, `cotizaciones`, `precios`, con `controllers/`, `presenters/` y `gateways/`.
* **Círculo 4 — `src/infrastructure/`:** `fastapi/` (`app.py`, `routers/`, `dependencies/`), `mysql/repositories/`, `sqlite/{models,repositories}/`, `settings/` (`config.py`, `logger.py`), `composicion/`, `cli/`, `plantillas/`, `operacion/` (puentes temporales).
* **Entrypoint:** `src/main.py` (`app = create_app()`).
* **Pruebas:** `tests/` (`unit/`, `integration/`, `e2e/`, `docs/`, `scripts/`, `deploy/`, `frontend/`, `test_architecture.py`).

### 4.3. Reglas de Arquitectura y Excepciones Declaradas
1. **Dependencia entre capas:** `domain/<c>` solo importa `stdlib`, `compartido` y `domain/<c>`; `application/<c>` no importa `adapters`, `infrastructure` ni frameworks; `adapters/<c>` no importa `infrastructure`.
2. **Puertos en Dominio:** `ports.py` (persistencia y servicios externos) vive en `src/domain/<ctx>/`.
3. **Crecimiento y God Components:** Ningún archivo de dominio/aplicación supera las 400 líneas efectivas (`tests/unit/arquitectura/test_god_components.py`).
4. **Licencias, cabeceras e `__init__.py` de 0 bytes:** Todo `.py` lleva `# SPDX-License-Identifier: AGPL-3.0-or-later` (`tests/unit/test_licencias.py`), cabecera de ruta relativa (`test_relative_path_headers`) y todo `__init__.py` mide `0` bytes (`v_init_vacio`).
5. **Excepciones declaradas en `tests/test_architecture.py` (`EXCEPCIONES`):** `()` (`0` excepciones). `DESVIOS` tiene 17 reglas y una sola con desvíos: `estructura_infrastructure`, por los 6 archivos de `src/infrastructure/operacion/`, que se retiran con #306.
6. **Jinja2 y generación de HTML (Regla 10 de plantilla — cumplida):**
   * FastAPI no renderiza plantillas en cada request (`0` usos de `fastapi.templating`, `Jinja2Templates` o `TemplateResponse`).
   * `jinja2` se importa únicamente en `src/infrastructure/plantillas/entorno.py` (con `StrictUndefined` y `select_autoescape`); `generar_sitio.py`, `paginas_internas.py` y `probar_correo.py` delegan en `renderizar()`.
   * `0` documentos HTML (`<!DOCTYPE` / `<html`) en `src/`: los correos HTML viven en `templates/correos/*.html.j2`.

### 4.4. Plantillas con Jinja2, CSS, JS y Sitio Estático
* **Entorno único (`src/infrastructure/plantillas/entorno.py`):** Centraliza `crear_entorno()` y `renderizar()`.
* **Sitio estático (variante Alias):** `templates/sitio/` + `data/catalogo.yaml` y `data/sitio/` se renderizan antes del despliegue hacia `public/index.html` y `public/politica-de-privacidad.html`.
* **Correos HTML:** `templates/correos/` (`_macros.html.j2`, `customer-confirmation.html.j2`, `internal-inquiry.html.j2`, `internal-quote.html.j2`, `whatsapp-inquiry.html.j2`, `smtp-test.html.j2`).
* **Activos y versionado:** `static/` (`css/`, `js/`, `fonts/`, `img/`) se publica bajo `assets/` con marcador `?v=__VERSION__` sustituido en el despliegue (`tests/frontend/test_versiones.py`).
* **Sincronía y verificación:** `tests/frontend/` valida coincidencia entre plantillas/YAML y `public/*.html`, URLs de `assets/`, balanceo de CSS (`test_validacion_html_css.py`), modos (`test_cta_modos.py`) y equivalencia JS (`tests/frontend/js/equivalencia_formulario.mjs`).

---

## 5. Gobernanza Normativa, Calidad & Verificación

### 5.1. Validación Arquitectónica y Diseño Limpio
El repositorio aplica verificación determinista por AST en dos suites complementarias:
* **`tests/test_architecture.py`:** Valida la plantilla de 4 círculos con una **línea base de desvíos (`DESVIOS`) que solo puede achicarse**. Cubre estructura de capas, dirección de dependencias, frameworks, sufijos (`UseCase`, `execute`, `Request`/`Response`, `Mapper`, `Controller`, `Presenter`, `Gateway`, `Repository`) e `__init__.py`.
* **`tests/unit/arquitectura/`:**
  * `test_dependencias.py` y `test_reglas_lote1.py`: aislamiento de dominio, contextos y `composicion/`.
  * `test_estructura.py`: coincidencia con `docs/referencia/estructura-objetivo.md`.
  * `test_god_components.py`: límites de líneas por archivo, clase y función.
  * `test_clean_design.py`: profundidad de herencia (`DEEP_INHERITANCE`) y detección de métodos intermediarios (`MIDDLE_MAN_METHOD`).
  * `test_margenes_no_se_mezclan.py` y `test_main_al_final.py`: invariantes de dominio y scripts.

### 5.2. Matriz de Verificación Automatizada (`./scripts/ci.sh`)
Todo cambio debe superar `./scripts/ci.sh` en local antes de abrir o mergear un PR:
1. Validación de scripts con `shellcheck -x -S warning`.
2. Linter y formato con `ruff check .` y `ruff format --check .`.
3. Análisis estático de tipos estricto con `mypy` (`strict = true` sobre `src` y `tests`, configurado en `pyproject.toml`).
4. Suite completa `pytest` en entorno aislado (`env -i`) con `pytest-xdist` y umbral de cobertura >= `93%` (`pyproject.toml` + `tests/unit/test_umbral_cobertura.py`).
5. Lint frontend con `eslint` (`scripts/node/eslint.config.mjs`) sobre `static/js` e inline, y `htmlhint` sobre los modos de `public/*.html`.

### 5.3. Estándares de Commits y PRs
* **Commits atómicos:** Una unidad lógica por commit, mensajes en español con formato `tipo(ámbito): descripción` y firma DCO (`git commit -s`).
* **Ramas:** Features desde `develop`, PR contra `develop` (< 500 líneas para merge automático según `AGENTS.md`). `main` es exclusivo del dueño.

---

## 6. Especificaciones Específicas de Dominio (www-madypack)

* **Motor de costos y precios aislado:** Vive dentro de `www-madypack` sin servicio aparte (`src/domain/costeo/`, `precios/`, `presupuestos/`, `remuneraciones/`). Consume Xubio por puertos; nunca se mezcla contribución marginal con ganancia neta (`tests/unit/arquitectura/test_margenes_no_se_mezclan.py`).
* **Datos personales y retención:** Detalle legal y técnico en `docs/referencia/uso-de-xubio-en-madypack.md` y `docs/referencia/retencion-plazos.md`.
* **Medición y analítica:** Bloque `MP_MEDICION` en `public/index.html` y guía en `docs/referencia/medicion-gtm.md` (no se modifica sin aprobación del dueño).
