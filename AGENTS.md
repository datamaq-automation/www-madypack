# AGENTS.md

Guía para agentes que trabajan en este repo.

## Arquitectura

- `public/` y `static/`: onepage estática de El Maizal. HTML en `public/index.html`, activos (CSS, JS, imágenes) en `static/` (publicados bajo `assets/`). Sin build. La medición (GA4 y Meta, con aviso de cookies) vive en `index.html`, bloque `MP_MEDICION`.
- `src/`: FastAPI con capas `domain/` (reglas puras e interfaces: `repositories.py` y `ports.py`), `application/`
  (casos de uso, DTOs y mappers), `adapters/` (controladores, presentadores y gateways) e `infrastructure/`
  (FastAPI, SQLite, configuración y composición). Plantilla y excepciones: `docs/referencia/estructura-objetivo.md`;
  validador: `tests/test_architecture.py`.
  Entrypoint ASGI en `src/main.py`. Jinja2 solo para generación estática de `public/politica-de-privacidad.html` en desarrollo/CI (sin renderizado dinámico en FastAPI). Python 3.12 o superior.
- `docs/referencia/contrato-api.md`: contrato del formulario, decisiones del dueño y supuestos pendientes.
- No hay PHP en el repo: el formulario es `POST /api/cotizaciones` (FastAPI). El PHP anterior quedó en el historial de git.

Reglas de la arquitectura:

- `domain/` no importa nada de FastAPI, SQLite ni SMTP.
- `application/` depende de interfaces (`Protocol`) definidas en `domain/<ctx>/repositories.py` (persistencia) y `domain/<ctx>/ports.py` (servicios externos), no de adaptadores concretos.
- La composición (cableado de adaptadores y casos de uso) vive en `infrastructure/composicion/`; la app FastAPI, en `infrastructure/fastapi/app.py`.

## Comandos

- Backend en desarrollo: `./run.sh` (Linux/macOS) o `.\run.ps1` (Windows).
- Backend en producción: `./run.sh prod --puerto 8000`. Exige `SECRETO_IP`.
- Probar el SMTP (un mail de prueba, solo con MAIL_HABILITADO=true): `./run.sh probar-correo --destino <casilla>`.
- CI completa: `./scripts/ci.sh` (ruff check, ruff format --check, mypy estricto, pytest).
- Solo tests: `.venv/bin/python -m pytest -q` desde la raíz.
- **Los tests no pueden depender de tu entorno** (Issue #240). `./scripts/ci.sh` corre pytest con `env -i` (solo `PATH`, un `HOME` temporal y lo mínimo de Python) y `tests/conftest.py` apunta la búsqueda de `.env` a una carpeta vacía. Un test que lea el `.env` o variables como `ENTORNO` o `SECRETO_IP` del usuario falla en el gate igual que en un checkout limpio: fijá la configuración con `monkeypatch.setenv` o con `cargar_ajustes(archivo)` sobre un archivo de `tmp_path`. Si el gate necesita una variable nueva, agregala al `env -i` de `scripts/ci.sh` y a `PERMITIDAS` en `tests/test_aislamiento.py`.
- **Umbral de cobertura** (Issue #240): `./scripts/ci.sh` falla si la cobertura de líneas y ramas cae por debajo de `fail_under` en `pyproject.toml` (hoy 93 %; la cobertura real ronda 95 %). El umbral **solo sube**: `tests/test_umbral_cobertura.py` falla si baja del piso. Para subirlo, subí `fail_under` y `PISO` juntos en un PR propio; para bajarlo hace falta decisión de la orquestadora, con el motivo en el PR.
- Pruebas del instalador de despliegue (`tests/deploy/`): ejecutan `deploy/instalar.sh` en una carpeta temporal con dobles de systemctl y de /api/health.
- Regenerar `public/politica-de-privacidad.html` tras editar `data/sitio/privacy-policy.yaml`: `PYTHONPATH=. .venv/bin/python -m src.infrastructure.cli.generar_sitio`.
- Regenerar `public/index.html` tras editar `templates/sitio/`: `PYTHONPATH=. .venv/bin/python -m src.infrastructure.cli.generar_sitio`.
- Shellcheck (si está instalado) sobre `run.sh`, `scripts/` y `deploy/instalar.sh`.

## Tests

- Dominio: `tests/domain/`.
- Aplicación con dobles en memoria: `tests/application/` (`fakes.py`).
- Adaptadores (SQLite contra archivo temporal, SMTP con fábrica inyectada): `tests/adapters/`.
- API con `TestClient`: `tests/api/`.
- Configuración: `tests/test_config.py`.
- Los datos de prueba son ficticios (`ana@ejemplo.test`, nombres inventados). No usar datos reales.

## Despliegue

- Transporte: el workflow envía un único stream por stdin al wrapper forzado. No hay scp ni sftp.
- Los scripts de `deploy/` se prueban con `tests/deploy/` (instalador y wrapper, en carpetas temporales).
- Cambiar el lock de dependencias solo con `./scripts/regenerar-requisitos.sh`. Nunca editar los `.txt` a mano.

## Quién decide qué

Se rige por la sección «Metodología de decisión y delegación» de `CLAUDE.md` del repositorio orquestador (`mady-orquestador`).
Lo propio de este repo:
- Qué ve el público (textos del catálogo, medidas visibles, precios mostrados, `public/`) es del dueño, aunque el cambio sea técnicamente chico.
- Los precios salen de la base del margen (costo completo, decisión del 23/11). El precio con o sin IVA, la alícuota y la vigencia son del dueño: no se infieren.
- Antes de guardar un dato aquí, se verifica si Xubio lo puede contener. Este repo consume listas de precios, productos y clientes: no es fuente de verdad. Lo que Xubio no cubre (mano de obra, gastos fijos, máquina) queda en el costeador, con parámetros fuera del repo.


## Ramas

- Flujo vigente: se rige por la sección «Flujo de ramas vigente» de `CLAUDE.md` del repositorio orquestador (`mady-orquestador`).
  Cada feature sale de `develop` actualizado y su PR va contra `develop`. `main` es solo del dueño.
- `main`: producción. En el repo público GitHub Actions corre en runners estándar (`ubuntu-latest`) junto con `./scripts/ci.sh` local en verde.
- Todo CD a staging y producción es estrictamente manual (disparado a mano desde GitHub Actions con aprobación de environment: `.github/workflows/desplegar-staging.yml` sobre `develop` y `.github/workflows/desplegar-produccion.yml` sobre `main`; `scripts/desplegar-staging.sh` y `scripts/desplegar-produccion.sh` quedan como respaldo local). Nunca crear un workflow que despliegue automáticamente en `push`.
- Los scripts de despliegue (`deploy/`) son borradores para DevOps: no se ejecutan en ningún servidor desde el repo.


## Reglas de trabajo

- Commits atómicos: un cambio con un propósito, que pase sus tests por sí solo.
- Mensajes en español, formato `tipo(ámbito): descripción` y firma DCO (`git commit -s`).
- Todo archivo nuevo de código (`.py`, `.sh`, `.ps1`) debe incluir `SPDX-License-Identifier: AGPL-3.0-or-later`; `./scripts/ci.sh` (`tests/test_licencias.py`) falla si falta o si se agrega una dependencia incompatible con `AGPL-3.0-or-later`.
- Nunca subir `datos/`, `cgi-bin/`, `.env`, claves ni CSV. Ya están en `.gitignore`.
- Push solo de ramas de feature y PRs contra `develop`, según el flujo de `mady/CLAUDE.md`. Sin remotos nuevos ni cambios en el VPS sin aprobación del dueño.

## Canal de reporte

Se rige por la sección «Canal de comunicación» de `CLAUDE.md` del repositorio orquestador (`mady-orquestador`): esta sesión reporta solo a la orquestadora, con `SendMessage`.
- No cambiar la casilla de promociones ni el bloque `MP_MEDICION` sin aprobación del dueño.
- Los supuestos de `docs/referencia/contrato-api.md` se marcan como "supuesto, pendiente de confirmación". Cambiarlos requiere confirmación del dueño.


## Confidencialidad y trazabilidad (ISO 27001 / 9001)

- Costos, márgenes, precios de venta y datos de clientes de las planillas nunca entran al repo ni al sitio.
- Ningún endpoint público devuelve costo, margen ni la versión de la lista: lo garantiza `backend/tests/api/test_publico_sin_costos.py`.
- El YAML de costos va fuera del repo, con permisos 0600. El cargador se niega a leerlo si los permisos no son esos.
- Cada cotización guarda la versión de la lista de precios con la que se calculó (columna `version_precios`, PR #262). Un cambio que agrega una columna a la base se anota en los riesgos del PR `develop` → `main` y pide respaldo previo al despliegue: el instalador no migra ni respalda.
- Las medidas del costeo salen de una tabla explícita (`_ANCHO_REAL_MM` en `presupuestador/costeo/application/costo_de_combinacion.py`). No se deriva nada del texto de la medida. Las bolsas «12» miden 12,5 cm de ancho. El texto público del catálogo no cambia sin decisión del dueño.


## Merges a develop

Regla del dueño (13/12/2026): los merges a `develop` son automáticos, sin pedir autorización, cuando el PR cumple todo esto:

- menos de 500 líneas cambiadas;
- `./scripts/ci.sh` local en verde, desde la raíz;
- mergeable;
- no toca servidor, secretos ni configuración de producción;
- no dispara un despliegue.

Lo que no cumpla esos criterios se consulta a la orquestadora. El merge a `main` es solo del dueño. Esta regla no cambia los permisos de la sesión: si el clasificador de permisos bloquea un merge, la aprobación la da el dueño en la terminal de la sesión.
