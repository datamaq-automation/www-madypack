# Auditoría Técnica: `www-madypack` vs. `srs-spec-backend-fastapi.md`

> **Documento:** `docs/auditoria-srs-spec.md`  
> **Fecha:** `2026-12-21`  
> **Referencia comparada:** `datamaq-automation/spec/blob/main/backend/srs-spec-backend-fastapi.md`  
> **SRS actualizado:** [srs-spec-www-madypack.md](../srs-spec-www-madypack.md)

Esta auditoría compara el estado real de `www-madypack` (`src/`, `tests/`, `scripts/`, `static/`, `templates/`, `docs/`) contra las Secciones 3, 4 y 5 de la plantilla `srs-spec-backend-fastapi.md`.

---

## 1. Resumen de Estado por Área

| Área de la Plantilla | Estado | Observación Principal |
| :--- | :--- | :--- |
| **4.1 Stack y Tipado** | Difiere por diseño | Usa Python 3.12+, `mypy --strict` (en `src` y `tests`), `sqlite3` + `PyMySQL` y `pydantic-settings` (`Ajustes`). |
| **4.2 Estructura 4 Círculos** | Cumple con desvíos acotados | `DESVIOS` decreciente en `tests/test_architecture.py`; `repositories.py` separado de `ports.py`. |
| **4.3 Config y Logging** | Cumple parcial | `Ajustes` y `logger.py` centralizados; `src/infrastructure/operacion/` aún lee `os.environ` directo y usa `print()`. |
| **4.4 Reglas 1–10** | Cumple parcial | Reglas 1, 3, 4, 5, 9, 10 cumplidas. Brechas en Regla 2 (`operacion/__init__.py` = 311 bytes), Regla 6 (imports sin `src.`) y Regla 8 (usa SPDX en vez de path header). |
| **4.4 Plantillas Jinja2** | Cumple | Único `Environment` en `src/infrastructure/plantillas/entorno.py` con `StrictUndefined` y `autoescape`; 0 renders en FastAPI. |
| **4.4 CSS del Sitio y Correos** | Brecha parcial | `tests/frontend/test_validacion_html_css.py` valida balanceo; faltan reglas 1–6 (colores solo en `tokens.css`, BEM, `!important`, breakpoints) y `_tokens.j2` en `templates/emails/`. |
| **4.4 JS del Sitio** | Cumple parcial | `eslint.config.mjs` bloquea `console`; faltan `no-restricted-globals` en `dominio.js`, `max-lines` en eslint y ejecución de `node --test` dentro de `ci.sh`. |
| **4.4 Scripts de Shell** | Brecha parcial | `ci.sh` pasa `shellcheck -x -S warning` sobre una lista fija (no `git ls-files`); falta `tests/scripts/test_convenciones.py`. |
| **4.4 Documentación (`.md`)** | Brecha parcial | `docs/` es plano (sin `docs/README.md`, `guias/`, `referencia/`, `decisiones/`) y falta `tests/docs/test_documentacion.py`. |
| **5.2 Guantelete (11 baterías)** | Brecha parcial | Faltan baterías AST para `os.environ`, SQL crudo, imports relativos, `print()` y secretos en `test_architecture.py` (parte cubierta por `mypy`, `ruff` y `.gitleaks.toml`). |
| **5.3 Clean Design & God Components** | Brecha parcial | `test_god_components.py` completo; `test_clean_design.py` solo valida `DEEP_INHERITANCE` y `MIDDLE_MAN_METHOD` (faltan 4 detectores y flags `--strict`/`--json`). |
| **5.6 Config Editor (Pyright/VSCode)** | Difiere por diseño | Repo usa `mypy` en `src` y `tests`; no usa `pyrightconfig.json` ni `.vscode/settings.json`. |

---

## 2. Detalle de Diferencias Intencionales vs. Brechas Reales

### 2.1. Diferencias por Diseño Propio del Repositorio (No requieren cambio salvo decisión explícita)
1. **`mypy --strict` sobre `src` y `tests` vs. `pyright src/`:** `pyproject.toml` y `scripts/ci.sh` validan todo el código (incluidos tests) con `mypy` estricto. Por diseño, no existen `pyrightconfig.json` ni `.vscode/settings.json`.
2. **Imports desde `src` sin prefijo (`from domain...`):** `pyproject.toml` fija `pythonpath = ["src", "scripts"]`, por lo que los imports absolutos omiten `src.` (a diferencia de `from src....` en la plantilla).
3. **Cabecera SPDX vs. Cabecera de Path Relativo:** `tests/test_licencias.py` exige `# SPDX-License-Identifier: AGPL-3.0-or-later` en todo archivo nuevo en lugar de `"""src/..."""`.
4. **Persistencia nativa (`sqlite3` + `PyMySQL`) vs. ORM SQLAlchemy:** El dominio y los repositorios no usan ORM.
5. **Separación `repositories.py` / `ports.py` en `domain/<ctx>/`:** Documentada en `AGENTS.md` y `docs/estructura-objetivo.md` (la plantilla sugiere unificar todo en `ports.py`).

### 2.2. Brechas Técnicas Detectadas
1. **`__init__.py` no vacío:** `src/infrastructure/operacion/__init__.py` pesa **311 bytes** (debería ser 0 bytes según Regla 2; `test_architecture.py` lo omite porque `src/infrastructure/operacion/` está en `EXCEPCIONES`).
2. **Acceso directo a `os.environ` y `print()` en `src/infrastructure/operacion/` y `cli/`:** Módulos como `estado_respaldo.py`, `subir_respaldo_r2.py` e `indexacion.py` leen `os.environ.get(...)` fuera de `settings/config.py` y usan `print()` para salida CLI.
3. **Deuda en `DESVIOS` de `tests/test_architecture.py`:** Persisten desvíos heredados en `estructura_application` (1 archivo), `estructura_infrastructure` (21 archivos), `estructura_tests` (21 entradas), `sufijo_usecase` (14) y `execute_usecase` (29).
4. **Detectores faltantes en `tests/arquitectura/test_clean_design.py`:** Faltan `UNREACHABLE_FILE`, `GHOST_INTERFACE`, `ORPHAN_PRIVATE_SYMBOL`, `SPECULATIVE_MICRO_FILE` y soporte CLI `--strict` / `--json`.
5. **Baterías AST faltantes en `tests/test_architecture.py`:** No hay pruebas AST explícitas para `test_no_raw_sql_formatting`, `test_no_os_environ_direct_access`, `test_no_relative_imports` ni `test_no_unstructured_prints`.
6. **Reglas CSS y correos HTML:** `static/css/estilos.css` (~36,5 KB) no está dividido por página/sección y `tests/frontend/test_validacion_html_css.py` no verifica aún colores fuera de `tokens.css`, prefijos BEM ni `!important` restringido. En `templates/emails/` se usa `_macros.html.j2` en lugar de `_tokens.j2` con paridad contra `tokens.css`.
7. **JS y `ci.sh`:** `scripts/node/eslint.config.mjs` no aplica aún `no-restricted-globals` a `dominio.js`, `no-restricted-syntax` (`window.*`/`globalThis.*`) ni `max-lines`. `scripts/ci.sh` no ejecuta `node --test tests/frontend/js/` dentro del gate automático.
8. **Shellcheck dinámico y convenciones de scripts:** `scripts/ci.sh` lista manualmente los `.sh` para `shellcheck` en vez de usar `git ls-files '*.sh' '.githooks/*'`; no existe `tests/scripts/test_convenciones.py`.
9. **Estructura e índice de `docs/`:** `docs/` reúne ~50 archivos en raíz sin `docs/README.md` ni subcarpetas `guias/`, `referencia/`, `decisiones/`, y sin `tests/docs/test_documentacion.py`.

---

## 3. Backlog Priorizado de Brechas (Issues / Tareas Propuestas)

### P0 — Higiene de Arquitectura y Seguridad en CI
1. **Vaciar `src/infrastructure/operacion/__init__.py` a 0 bytes** y validar `v_init_vacio` sobre todo `src/` sin excluir `operacion/__init__.py`.
2. **Dynamic `shellcheck` en `scripts/ci.sh`:** Reemplazar la lista manual de scripts por `git ls-files -z '*.sh' '.githooks/*' | xargs -0 shellcheck -x -S warning` para evitar que nuevos scripts queden sin análisis.
3. **Ejecutar `node --test tests/frontend/js/` en `scripts/ci.sh`:** Integrar las pruebas unitarias JS en el gate de CI.

### P1 — Guantelete AST, Clean Design y Reglas Frontend
4. **Completar `tests/arquitectura/test_clean_design.py`:** Incorporar `UNREACHABLE_FILE`, `GHOST_INTERFACE`, `ORPHAN_PRIVATE_SYMBOL` y `SPECULATIVE_MICRO_FILE` con línea base decreciente o `--strict`/`--json`.
5. **Agregar baterías AST faltantes en `tests/test_architecture.py`:** `test_no_raw_sql_formatting`, `test_no_relative_imports`, `test_no_os_environ_direct_access` (con excepción declarada de `operacion/` mientras se migra a `Ajustes`) y `test_no_unstructured_prints`.
6. **Endurecer reglas JS en `scripts/node/eslint.config.mjs`:** Agregar `no-restricted-globals` para `**/dominio.js`, `no-restricted-syntax` contra asignaciones en `window`/`globalThis` y `max-lines` (400 líneas).
7. **Endurecer reglas CSS y tokens de correo:** Agregar validaciones CSS 1–6 en `tests/frontend/` y evaluar división de `static/css/estilos.css` + adopción de `_tokens.j2` en `templates/emails/`.

### P2 — Reducción de Deuda y Gobernanza Documental
8. **Reducir `DESVIOS` en `tests/test_architecture.py`:** Migrar progresivamente `sufijo_usecase` (14), `execute_usecase` (29) y `estructura_infrastructure` (21) hacia `composicion/` y clases `*UseCase(execute)`.
9. **Agregar `tests/scripts/test_convenciones.py`:** Verificar encabezados, `set -euo pipefail`, ausencia de `python -c`/heredocs y límite de 400 líneas en `.sh`.
10. **Organizar `docs/` con índice `docs/README.md` y `tests/docs/test_documentacion.py`:** Clasificar documentos en `guias/`, `referencia/`, `decisiones/` y `specs/`, y validar links relativos y rutas existentes en CI (previa coordinación de redirecciones internas con `mady`).
11. **Confirmar pendientes del dueño en el SRS:** Definir formalmente latencia p95 (`NFR-01`), volumen/concurrencia objetivo (`NFR-02`), SLA/ventanas de soporte (`NFR-03`, Secc. 1.3) y escalera de conversión comercial (Secc. 2.3).
