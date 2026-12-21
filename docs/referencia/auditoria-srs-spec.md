# Auditoría Técnica: `www-madypack` vs. `srs-spec-backend-fastapi.md`

> **Documento:** `docs/referencia/auditoria-srs-spec.md`  
> **Fecha:** `2026-12-21`  
> **Referencia comparada:** `datamaq-automation/spec/blob/main/backend/srs-spec-backend-fastapi.md`  
> **SRS actualizado:** [srs-spec-www-madypack.md](../srs-spec-www-madypack.md)

Esta auditoría compara el estado vigente de `www-madypack` (`src/`, `tests/`, `scripts/`, `static/`, `templates/`, `docs/`) contra las Secciones 3, 4 y 5 de la plantilla `srs-spec-backend-fastapi.md`.

---

## 1. Resumen de Estado por Área

| Área de la Plantilla | Estado | Situación Vigente |
| :--- | :--- | :--- |
| **4.1 Stack y Tipado** | Cumple / Extendido | Python 3.12+, `mypy --strict` (en `src` y `tests`), `sqlite3` + `PyMySQL`, `pydantic-settings` (`Ajustes`), `pyrightconfig.json`. |
| **4.2 Estructura 4 Círculos** | **Resuelta (0 desvíos)** | `0` desvíos en las 17 reglas de `tests/test_architecture.py` y `0` excepciones (`EXCEPCIONES = ()`). |
| **4.3 Config y Logging** | **Resuelta** | `Ajustes` y `logger.py` centralizados; `os.environ` concentrado en `settings/config.py` (`test_no_os_environ_direct_access`). |
| **4.4 Reglas 1–10** | **Resuelta** | `0` bytes en `__init__.py`, imports `from src.*`, cabeceras SPDX + ruta relativa (`test_relative_path_headers`), Jinja2 solo en `plantillas/`. |
| **4.4 Plantillas Jinja2** | **Resuelta** | `templates/sitio/` y `templates/correos/_tokens.j2` con paridad verificada contra `static/css/tokens.css`. |
| **4.4 CSS del Sitio y Correos** | **Resuelta** | `estilos.css` dividido en `inicio.css` + `componentes.css` (< 400 líneas); `tests/frontend/test_css.py` verifica reglas 1–6. |
| **4.4 JS del Sitio** | Cumple (salvo `MP_MEDICION`) | `node --test` en `ci.sh` (`cotizacion.test.mjs`, `opiniones.test.mjs`) y reglas `max-lines` / `no-restricted-globals` en `eslint.config.mjs`. |
| **4.4 Scripts de Shell** | **Resuelta** | `shellcheck` dinámico con `git ls-files` en `scripts/ci.sh` y `tests/scripts/test_convenciones.py`. |
| **4.4 Documentación (`.md`)** | **Resuelta** | `docs/README.md`, `guias/`, `referencia/`, `specs/` y `tests/docs/test_documentacion.py`. |
| **5.2 Guantelete (11 baterías)** | **Resuelta** | Todas las baterías AST activas en `tests/test_architecture.py` (`0` desvíos). |
| **5.3 Clean Design & God Components** | **Resuelta** | `test_god_components.py` y `test_clean_design.py` (`DEEP_INHERITANCE`, `MIDDLE_MAN_METHOD`, `SPECULATIVE_MICRO_FILE`, `ORPHAN_PRIVATE_SYMBOL`, `GHOST_INTERFACE`, `UNREACHABLE_FILE`, `--strict`/`--json`). |
| **5.6 Config Editor (Pyright/VSCode)** | **Resuelta** | `pyrightconfig.json` y `.vscode/settings.json` versionados (`.gitignore` actualizado). |

---

## 2. Pendientes Exclusivos del Dueño / Negocio
1. **NFR-01 / NFR-02 / NFR-03 en `docs/srs-spec-www-madypack.md`:** Definir umbrales formales de latencia p95, volumen objetivo, SLA y ventanas de mantenimiento.
2. **Escalera de conversión (Secc. 2.3 del SRS):** Confirmar definición comercial de niveles de servicio.
3. **Bloque `MP_MEDICION` / `MP_FORMULARIO`:** Protegidos por regla explícita en `AGENTS.md`; cualquier cambio de configuración global en `static/js/` requiere aprobación del dueño.
4. **Integración a `develop`:** La rama `refactor/alineacion-canonica-completa` supera las 500 líneas de diff y requiere aprobación de la orquestadora/dueño para su merge a `develop`.
