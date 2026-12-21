# SRS-SPECS: www-madypack — Single Source of Truth (SSOT) & Especificación del Sistema

> **Documento:** `docs/srs-spec-www-madypack.md`  
> **Versión:** `2.0.0`  
> **Estado:** `En revisión (alineado a plantilla srs-spec-backend-fastapi.md y estructura 4 círculos)`  
> **Fecha:** `2026-12-16`  
> **Autor(es):** `Equipo Madypack / Sesión www-madypack`  
> **Repositorio / Módulo:** `www-madypack` (`src/` + `public/` + `static/`)

Glosario de costo, margen y precio: [margenes-glosario-y-flujo.md](margenes-glosario-y-flujo.md).  
Este documento es la especificación técnica del repositorio; **no duplica** reglas que viven en `AGENTS.md`, `docs/referencia/estructura-objetivo.md`, `docs/referencia/arquitectura-ddd.md` ni `docs/referencia/contrato-api.md`, sino que las referencia y consolida.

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
| **1. Activos & Entorno Operativo** | Planillas de producción, listas de precios e integración con Xubio y Chatwoot. | Importadores validados (`costeo`, `precios`), puertos hacia Xubio (`bandeja_salida`), base SQLite operativa y MySQL (PyMySQL) para costeo. |
| **2. Software & Lógica de Negocio** | Motor de costos aislado, cotizador público y asistente conversacional. | Backend FastAPI en 4 círculos (`src/domain`, `src/application`, `src/adapters`, `src/infrastructure`) + sitio estático sin build (`public/`, `static/`). |
| **3. Impacto Económico & ROI** | Precios basados en costo completo + margen con trazabilidad sin exponer información sensible. | Registro de `version_precios` por cotización; endpoints públicos verificados sin costos ni márgenes (`tests/api/test_publico_sin_costos.py`). |

### 1.3. Coordinación Operativa, Roles & Seguridad
* **Liderazgo Técnico / Responsable:** Dueño del proyecto y sesión orquestadora `mady` (`mady/CLAUDE.md` y `AGENTS.md`).
* **Ventanas Operativas & Disponibilidad:** Despliegues estrictamente manuales; respaldos y verificación de base de datos vía scripts de `src/infrastructure/operacion/`.
* **Habilitaciones, Normativas & Seguridad:**
  * Trazabilidad y confidencialidad alineadas con ISO 27001 / 9001 (`AGENTS.md`): costos, márgenes y datos de clientes de planillas nunca entran al repo ni a endpoints públicos.
  * Cabeceras de seguridad, CSP en modo informe (`docs/referencia/csp-report-only-borrador.md`), verificación antibots Turnstile (`docs/guias/activacion-turnstile.md`), límite de cuerpo (413) y tasa (429).
  * Secretos aislados fuera de git (`.env` y YAML de costos con permisos `0600`).

---

## 2. Modelo de Negocio & Gobernanza

### 2.1. Matriz del Business Model Canvas (Resumen Operativo)
Las decisiones de negocio y del dueño viven en `docs/referencia/uso-de-xubio-en-madypack.md`, `docs/referencia/contrato-api.md` y en el repositorio orquestador (`mady`). A nivel de software:

| Bloque Canvas | Definición en este Proyecto | Componentes Clave en el Software |
| :--- | :--- | :--- |
| **Socios Clave (KP)** | Xubio (ERP/facturación/listas), Chatwoot (atención), Cloudflare Turnstile, Google Places. | Gateways en `src/adapters/cotizaciones/gateways/` y `src/adapters/asistente/gateways/`. |
| **Actividades Clave (KA)** | Captación de cotizaciones, cálculo de costo completo/tarifas y derivación comercial. | Casos de uso en `src/application/cotizaciones/`, `costeo/`, `precios/`, `asistente/`. |
| **Recursos Clave (KR)** | Catálogo de medidas/combinaciones, reglas de costeo y rutas productivas. | `src/domain/catalogo/`, `src/domain/costeo/`, `src/domain/precios/`, `src/domain/remuneraciones/`. |
| **Propuesta de Valor (VP)** | Cotización pública simple sin exponer costos + precios internos trazables. | `POST /api/cotizaciones`, asistente conversacional y generador de lista de intercambio v2. |
| **Relación con Clientes (CR)** | Confirmación por correo, widget de asistente y derivación a WhatsApp/Chatwoot. | `Smtp` gateway, `chatwoot_http.py`, `agent_bot_http.py`. |
| **Canales de Distribución (CH)** | Web estática (`public/index.html`) y API REST/WebSocket FastAPI. | `src/infrastructure/fastapi/routers/cotizaciones.py` y `src/infrastructure/fastapi/app.py`. |
| **Segmentos de Clientes (CS)** | Público general (cotización/asistente) y operación interna (CLI/costeo/precios). | Endpoints públicos vs. scripts y CLI de `src/infrastructure/operacion/` y `composicion/`. |
| **Estructura de Costos (CS)** | VPS único, almacenamiento R2 para respaldos y operación de SMTP/Xubio. | `src/infrastructure/operacion/respaldar_base.py`, `subir_respaldo_r2.py`. |
| **Fuentes de Ingresos (RS)** | Venta offline / facturada en Xubio a partir de cotizaciones aprobadas. | Bandeja de salida hacia Xubio (`src/domain/cotizaciones/`). |

### 2.2. Gobernanza de Agentes IA
* La orquestación multi-repo vive en `mady/CLAUDE.md` (sesión orquestadora `mady` y sesiones hijas por repositorio).
* Las reglas locales de este repositorio viven en `AGENTS.md` (commits atómicos con firma DCO `-s`, licencia `AGPL-3.0-or-later`, PRs < 400 líneas contra `develop`, `main` exclusivo del dueño).

---

## 3. Especificación de Requisitos de Software (SRS)

### 3.1. Requisitos Funcionales (FR)
| ID | Requisito | Verificación |
| :--- | :--- | :--- |
| **FR-01** | **Ingesta y Validación:** El lector de la planilla de producción y la lista de precios de Xubio validan el esquema y rechazan lo inválido (`ProduccionInvalida`, `ListaInvalida`). | `tests/presupuestador/costeo/`, `tests/presupuestador/precios/` |
| **FR-02** | **Persistencia Transaccional:** Cotizaciones y estado del asistente en SQLite (`src/infrastructure/sqlite/`); valores de costo con historial, vigencia y rutas en MySQL (PyMySQL) con migraciones SQL versionadas (`src/adapters/costeo/migraciones_sql/`). | `tests/adapters/test_sqlite*.py`, `tests/presupuestador/costeo/` |
| **FR-03** | **Salida hacia Xubio y Notificaciones:** Bandeja de salida idempotente por clave externa, reintentos con backoff exponencial (`60s × 2^n`, tope `6h`, máx. 8 intentos), confirmación que purga el cuerpo, y envío SMTP / Chatwoot. | `tests/application/test_envio_reintento.py`, `tests/adapters/test_correo_smtp.py` |
| **FR-04** | **Control de Acceso y Confidencialidad:** Ningún endpoint público devuelve costos, márgenes ni versiones internas; los endpoints internos/webhooks validan firma/token según contrato. | `tests/api/test_publico_sin_costos.py`, `tests/api/test_superficie_publica.py` |
| **FR-05** | **Seguridad y Anti-Abuso:** Límite de tamaño de cuerpo (`413`), rate limiting (`429`), verificación Turnstile, cabeceras de seguridad y sanitización estricta de entradas. | `tests/api/test_endurecimiento.py`, `tests/adapters/test_turnstile.py` |
| **FR-06** | **Lista de Intercambio v2 (SKU):** Generación de SKU propio (`<modelo><M\|B><080\|100><sufijo>`), sufijos `SML`, `CML`, `SMI`, `CMI`, hash sobre `{codigo, precio}` ordenados. | `src/application/precios/use_cases/lista_intercambio.py`, `tests/e2e/test_hito_lista_tarifa.py` |
| **FR-07** | **Correspondencia Combinación → SKU y Costeo por Variante/Ruta:** Mapeo explícito por medida (`_ANCHO_REAL_MM`), gramaje, manijas/impresión y rutas por defecto (`R1`, `R7`, `R2`, `R6`). | `src/application/costeo/use_cases/`, `tests/e2e/test_hito_rutas_sku.py` |
| **FR-08** | **Retención y Supresión de Datos Personales:** Purga automática según `RETENCION_COTIZACIONES_MESES` (12 meses por defecto) y vaciado de hash de IP a los 90 días; supresión a pedido. | `src/infrastructure/operacion/retencion.py`, `purga.py`, `suprimir.py`, `tests/infrastructure/test_retencion*.py` |

### 3.2. Requisitos No Funcionales (NFR)
| ID | Requisito | Estado / Verificación |
| :--- | :--- | :--- |
| **NFR-01** | **Latencia p95 en lecturas** | Pendiente de definición por el dueño (no se infiere). |
| **NFR-02** | **Concurrencia & Throughput** | Pruebas de concurrencia SQLite y API en `tests/concurrencia/` y `tests/api/test_concurrencia.py`. Volumen objetivo pendiente del dueño. |
| **NFR-03** | **Disponibilidad & Resiliencia** | SLA no definido (VPS único). Respaldos automatizados y verificación en `src/infrastructure/operacion/`. |
| **NFR-04** | **Seguridad y Cifrado** | TLS en producción, `.env` fuera de git, YAML de costos con permisos `0600` (`tests/test_parametros_no_versionados.py`, `tests/test_config.py`). |
| **NFR-05** | **Conformidad Arquitectónica** | 100% de cumplimiento en `tests/test_architecture.py` (línea base decreciente) y `tests/arquitectura/`. |
| **NFR-06** | **Calidad, Cobertura y Aislamiento** | `./scripts/ci.sh` en verde: Ruff (`check` + `format --check`), `mypy` estricto, `pytest` con `env -i` y cobertura >= `fail_under` (`93%` en `pyproject.toml`, `tests/test_umbral_cobertura.py`). |
| **NFR-07** | **Tamaño de PR** | Menos de 400 líneas cambiadas para merge automático a `develop` (`AGENTS.md`). |

---

## 4. Stack Tecnológico, Arquitectura Limpia & Convenciones

### 4.1. Stack Tecnológico Base
* **Lenguaje:** Python 3.12+ (`pyproject.toml`: `requires-python = ">=3.12"`).
* **Arquitectura:** Clean Architecture de 4 Círculos + Bounded Contexts (`docs/referencia/estructura-objetivo.md`).
* **Framework Web:** FastAPI + Uvicorn (OpenAPI y WebSockets para asistente).
* **Validación & Configuración:** Pydantic v2 y `pydantic-settings` (`src/infrastructure/settings/config.py`).
* **Persistencia:** SQLite (`sqlite3`, `src/infrastructure/sqlite/`) y MySQL (`PyMySQL`, `src/adapters/costeo/gateways/`).
* **Generación Estática:** Jinja2 + YAML exclusivamente para `public/index.html` y `public/politica-de-privacidad.html` en build/operación.
* **Testing & Calidad:** Pytest (`pytest-xdist`, `pytest-cov`, `httpx`), Ruff (`E, F, I, B, UP, SIM, RUF`), Mypy (`strict = true`), Shellcheck.

### 4.2. Estructura de Directorios (4 Círculos)
El árbol completo y las decisiones de mapeo (`M0`–`M3`) se documentan en `docs/referencia/estructura-objetivo.md` y se verifican en `tests/arquitectura/test_estructura.py` y `tests/test_architecture.py`:

* **Círculo 1 — `src/domain/`:**
  * Contextos activos: `catalogo` (núcleo compartido), `asistente`, `costeo`, `cotizaciones`, `precios`, `presupuestos`, `remuneraciones`.
  * Archivos por contexto: `entities.py`, `value_objects.py`, `services.py`, `repositories.py` (`{Entidad}Repository`), `ports.py` (`{Servicio}Gateway`), `events.py`, `exceptions.py`.
* **Círculo 2 — `src/application/`:**
  * Contextos activos: `asistente`, `costeo`, `cotizaciones`, `precios`, `presupuestos`, `integracion_xubio`.
  * Subcarpetas objetivo: `use_cases/` (`{X}UseCase` con método `execute`), `dtos/` (`{X}Request`, `{X}Response`), `mappers/`.
* **Círculo 3 — `src/adapters/`:**
  * Contextos activos: `asistente`, `costeo`, `cotizaciones`, `precios`, `presupuestos`, `integracion_xubio`.
  * Subcarpetas objetivo: `controllers/` (`{X}Controller`), `presenters/` (`{X}Presenter`), `gateways/` (`{Tecnologia}{Servicio}Gateway`), `view_models/`.
* **Círculo 4 — `src/infrastructure/`:**
  * `fastapi/` (`app.py`, `routers/` — incluyendo `routers/asistente/` y `routers/cotizaciones.py` —, `endurecimiento.py`, `ip_cliente.py`, etc.), `mysql/repositories/` (persistencia y migraciones MySQL de `costeo`), `sqlite/`, `settings/` (`config.py`, `logger.py`), `composicion/`, `operacion/`.
* **Entrypoint:** `src/main.py` (`app = create_app()`).
* **Pruebas:** `tests/` (`unit`/`domain`/`application`, `adapters`, `api`, `arquitectura`, `composicion`, `concurrencia`, `deploy`, `e2e`, `frontend`, `infrastructure`, `presupuestador`, `remuneraciones`, `test_architecture.py`).

### 4.3. Reglas de Arquitectura y Excepciones Declaradas
1. **Dependencia entre capas:**
   * `domain/<c>` solo importa `stdlib`, `catalogo` y `domain/<c>`.
   * `application/<c>` no importa `adapters`, `infrastructure` ni frameworks (`fastapi`, `starlette`, `sqlite3`, `httpx`).
   * `adapters/<c>` no importa `infrastructure`; frameworks web solo en `infrastructure/` y `adapters/<c>/gateways/`.
   * Ningún contexto de negocio importa a otro, salvo `catalogo` (y `infrastructure/composicion/` para cableado).
2. **Puertos en Dominio:** `repositories.py` (persistencia) y `ports.py` (servicios externos) viven en `src/domain/<ctx>/`.
3. **Crecimiento y God Components:** Ningún archivo de dominio/aplicación supera las 400 líneas efectivas (`tests/arquitectura/test_god_components.py`); si las supera, se divide en carpeta por tema.
4. **Licencias e `__init__.py` de 0 bytes:** Todo `.py` nuevo lleva cabecera `# SPDX-License-Identifier: AGPL-3.0-or-later`; `tests/test_licencias.py` exime explícitamente a los `__init__.py` de 0 bytes, por lo que todo `__init__.py` nuevo debe crearse con 0 bytes y los existentes en `DESVIOS["init_vacio"]` corresponden únicamente a deuda previa pendiente de vaciado.
5. **Excepciones declaradas en `tests/test_architecture.py` (`EXCEPCIONES`):**
   * `src/infrastructure/operacion/`: scripts programados de operación.
   * `src/application/asistente/gateways/` (14 módulos de cálculo NLP/IR): deuda técnica declarada explícitamente.
   * `tests/frontend/` y `tests/deploy/`: suites adicionales declaradas en `docs/referencia/estructura-objetivo.md`.
6. **Jinja2 y generación de HTML (Regla 10 de plantilla — cumplida):**
   * FastAPI no renderiza plantillas en cada request (`0` usos de `fastapi.templating`, `Jinja2Templates` o `TemplateResponse`).
   * `jinja2` se importa únicamente en `src/infrastructure/plantillas/entorno.py` (con `StrictUndefined` y `select_autoescape`); `generar_sitio.py`, `generar_politica_privacidad.py` y `probar_correo.py` delegan en `renderizar()`.
   * `0` documentos HTML (`<!DOCTYPE` / `<html`) en `src/`: los 5 correos HTML viven en `templates/correos/*.html.j2` y los casos de uso de `application/cotizaciones` reciben el renderizador por inyección sin acoplarse a `jinja2`.

### 4.4. Plantillas con Jinja2 y Sitio Estático
* **Entorno único (`src/infrastructure/plantillas/entorno.py`):** Centraliza `crear_entorno()` y `renderizar()` con `StrictUndefined` y `autoescape`.
* **Sitio estático (variante Alias):** `templates/` (`base.html.j2`, `pages/`, `sections/`, `components/`) + `content/` (`catalogo.yaml`, `preguntas.yaml`, `politica-de-privacidad.yaml`, `asistente/`) se renderizan antes del despliegue hacia `public/index.html` y `public/politica-de-privacidad.html`.
* **Correos HTML:** `templates/correos/` (`_macros.html.j2`, `cotizacion_interna.html.j2`, `consulta_interna.html.j2`, `confirmacion_cliente.html.j2`, `whatsapp_consulta.html.j2`, `prueba_smtp.html.j2`).
* **Activos y versionado:** `static/` (`css/`, `js/`, `fonts/`, `img/`) se publica bajo `assets/` con marcador `?v=__VERSION__` sustituido en el despliegue (`tests/frontend/test_versiones.py`).
* **Sincronía y verificación:** `tests/frontend/` valida coincidencia entre templates/YAML y `public/*.html`, existencia de URLs de `assets/` y reglas de modos (`test_cta_modos.py`, `test_validacion_html_css.py`).

---

## 5. Gobernanza Normativa, Calidad & Verificación

### 5.1. Validación Arquitectónica y Diseño Limpio
El repositorio aplica el enfoque de verificación determinista por AST en dos suites complementarias:
* **`tests/test_architecture.py`:** Valida la plantilla de 4 círculos con una **línea base de desvíos (`DESVIOS`) que solo puede achicarse** (un desvío nuevo falla; uno corregido que permanezca en la lista también falla). Cubre estructura de capas, dirección de dependencias, frameworks, sufijos (`UseCase`, `execute`, `Request`/`Response`, `Mapper`, `Controller`, `Presenter`, `Gateway`, `Repository`) e `__init__.py`. Actualmente **12 de 17 reglas** están en `0` desvíos (`direccion_dependencias`, `estructura_domain`, `estructura_adapters`, `frameworks`, `init_vacio`, `raiz_src`, `sufijo_dto`, `sufijo_mapper`, `sufijo_presenter`, `sufijo_gateway`, `sufijo_repository`, `sufijo_controller`).
* **`tests/arquitectura/`:**
  * `test_dependencias.py` y `test_reglas_lote1.py`: aislamiento de dominio, contextos y `composicion/`.
  * `test_estructura.py`: coincidencia con `docs/referencia/estructura-objetivo.md`.
  * `test_god_components.py`: límites de líneas por archivo, clase y función.
  * `test_clean_design.py`: profundidad de herencia y detección de métodos intermediarios (*middle man*).
  * `test_margenes_no_se_mezclan.py` y `test_main_al_final.py`: invariantes de dominio y scripts.

### 5.2. Matriz de Verificación Automatizada (`./scripts/ci.sh`)
Todo cambio debe superar `./scripts/ci.sh` en local antes de abrir o mergear un PR:
1. Validación de scripts con `shellcheck`.
2. Linter y formato con `ruff check .` y `ruff format --check .`.
3. Análisis estático de tipos estricto con `mypy` (`strict = true` sobre `src` y `tests`, configurado en `pyproject.toml`; este repositorio no utiliza `pyrightconfig.json` ni `.vscode/settings.json`).
4. Suite completa `pytest` en entorno aislado (`env -i`) con `pytest-xdist` y umbral de cobertura >= `93%` (`pyproject.toml` + `tests/test_umbral_cobertura.py`).

### 5.3. Estándares de Commits y PRs
* **Commits atómicos:** Una unidad lógica por commit, mensajes en español con formato `tipo(ámbito): descripción` y firma DCO (`git commit -s`).
* **Ramas:** Features desde `develop`, PR contra `develop` (< 400 líneas para merge automático). `main` es exclusivo del dueño.

---

## 6. Especificaciones Específicas de Dominio (www-madypack)

* **Motor de costos y precios aislado:** Vive dentro de `www-madypack` sin servicio aparte (`src/domain/costeo/`, `precios/`, `presupuestos/`, `remuneraciones/`). Consume Xubio por puertos; nunca se mezcla contribución marginal con ganancia neta (`tests/arquitectura/test_margenes_no_se_mezclan.py`).
* **Datos personales y retención:** Detalle legal y técnico en `docs/referencia/uso-de-xubio-en-madypack.md` y `docs/referencia/retencion-plazos.md`.
* **Medición y analítica:** Bloque `MP_MEDICION` en `public/index.html` y guía en `docs/referencia/medicion-gtm.md` (no se modifica sin aprobación del dueño).
