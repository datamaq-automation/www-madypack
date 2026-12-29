# www-madypack

Sitio de **MadyPack** (bolsas de papel, fábrica cooperativa en Garín, Buenos Aires).
Sitio estático y backend FastAPI del formulario de cotización.

## Estructura

```
public/          sitio publicado; los .html se generan desde templates/
templates/       plantillas Jinja2 del sitio
static/          CSS, JavaScript, fuentes e imágenes
data/             textos y datos del sitio
src/             backend: domain, application, adapters, infrastructure
tests/           pruebas
requirements/    dependencias fijadas
scripts/         ci.sh, despliegue y operación
deploy/          instalador, systemd y ejemplos de Apache y .env
docs/            documentación
run.sh, run.ps1  arranque del backend (Linux/macOS y Windows)
.env.example     variables de configuración, sin valores reales
datos/           base SQLite local (ignorada por git)
```

## Cómo correrlo

Requisitos: Python 3.12 o superior.

- Linux / macOS: `./run.sh` (desarrollo) o `./run.sh prod --puerto 8000`.
- Windows (PowerShell): `.\run.ps1` o `.\run.ps1 -Modo prod -Puerto 8000`.

El script crea `.venv`, instala las dependencias solo si cambiaron y copia
`.env.example` a `.env` si no existe. Después arranca uvicorn en `127.0.0.1`.

- `dev`: recarga automática y sirve `public/` desde FastAPI (en `http://127.0.0.1:8000/`).
- `prod`: sin recarga. El sitio lo sirve Apache (ver abajo). Exige `SECRETO_IP` en `.env`.

Rutas útiles con el backend levantado:

- `GET /api/health`: estado del servicio.
- `GET /api/medidas`: catálogo del formulario (medidas, manijas, papeles, logos, cantidad mínima).
- `POST /api/cotizaciones`: recibe el formulario (`multipart/form-data`).

## Configuración

Todo se configura con variables de entorno o `.env`. La lista completa y comentada está en
`.env.example`. Nunca se guardan secretos en el repo.

Los puntos principales:

- `MAIL_HABILITADO=false` por defecto. Con `false` la cotización se guarda y el mail queda
  "pendiente" (en el log queda constancia).
- `SMTP_*`, `MAIL_REMITENTE`, `MAIL_DESTINO`: correo por SMTP autenticado.
  - Remitente y usuario: `cotizacion@madypack.com.ar` (decidido por el dueño). Destino: `contacto@madypack.com.ar`.
  - `SMTP_HOST` debe ser `<host-del-servidor>` (puerto 587, STARTTLS). El certificado TLS es de ese
    nombre (Let's Encrypt); con `mail.madypack.com.ar` la verificación TLS falla. No desactivar la verificación.
- `RUTA_BASE_DATOS`: SQLite fuera de `public/`. Versión mínima de SQLite: 3.26, con las funciones JSON. El código no puede
  usar nada posterior (por ejemplo `RETURNING`): lo controla `tests/unit/infrastructure/test_sqlite_minimo.py`.
- `SECRETO_IP`: clave para el hash de IP. Obligatoria en prod.
- `CONFIAR_PROXY=true` detrás de Apache, para leer la IP real del cliente.

## Probar el envío de correo

Manda **un** mail de prueba con datos ficticios a la casilla que indiques. Solo funciona con
`MAIL_HABILITADO=true` en `.env`. No imprime credenciales.

```bash
./run.sh probar-correo --destino casilla@ejemplo.com
```

Sin `MAIL_HABILITADO=true` sale con código 2 y no envía nada. Si el SMTP falla, sale con código 1 y
el mensaje indica qué revisar.

## Reenviar mails pendientes

Si el correo estuvo apagado o falló, la cotización queda guardada con el mail "pendiente". Este comando
los reenvía:

```bash
./run.sh reenviar-pendientes                 # simulación: cuenta, no envía
./run.sh reenviar-pendientes --confirmar     # envía de verdad (requiere MAIL_HABILITADO=true)
./run.sh reenviar-pendientes --confirmar --lote 20 --pausa 2
```

- Sin `--confirmar` no envía nada. Con `MAIL_HABILITADO=false` tampoco, y lo dice.
- `--lote` limita cuántos se procesan por tipo de mail. `--pausa` espera entre envíos.
- Es seguro ejecutarlo dos veces o en paralelo: cada envío se reclama antes de salir, así que no se manda dos veces.
- La salida muestra solo conteos. Los logs solo tienen ids, nunca datos personales.
- Código de salida: 0 ok, 1 hubo fallos (quedan pendientes para la próxima corrida), 2 uso incorrecto.
- En Windows: `.\run.ps1 reenviar-pendientes -Confirmar`.

## Respaldar la base

Copia consistente de la base SQLite, aunque la app esté escribiendo. DevOps lo corre antes de cada despliegue:

```bash
./run.sh respaldar-base                       # guarda en datos/respaldos/
./run.sh respaldar-base --destino /ruta/carpeta
```

- Usa la API de backup de SQLite (no copia el archivo en caliente). Verifica `integrity_check` antes de publicar.
- El archivo sale con permisos 600 y nombre con fecha (`madypack-AAAAMMDD-HHMMSS.db`). No pisa respaldos existentes.
- La salida muestra solo la ruta y el conteo de cotizaciones. Nunca datos personales.
- Código de salida: 0 ok, 1 no se pudo respaldar (base inexistente, integridad fallida, sin permisos).

## Producción (decidido por el dueño: Apache sirve el sitio y hace proxy de la API)

Apache sirve `public/` y reenvía `/api/` al backend, que escucha solo en `127.0.0.1`. La configuración
completa está en `deploy/vhost-produccion.conf.ejemplo`. Con `ENTORNO=prod`, `SERVIR_FRONTEND` queda en false.

## Ramas y despliegue

- Las ramas y quién mergea: `docs/guias/flujo-de-ramas.md`.
- Cada push a `develop` o `main`, y cada PR, corre el CI (`.github/workflows/ci.yml`).
- El despliegue es siempre manual, desde Actions y con aprobación del dueño: a staging desde `develop`
  (`desplegar-staging.yml`) y a producción desde `main` con etiqueta (`desplegar-produccion.yml`).
- Requisitos del servidor, instalador y rollback: `deploy/LEEME.md`.
- `/api/health` devuelve el commit desplegado (`COMMIT` o el archivo `VERSION` del paquete).
- Dependencias de Python con hashes: `requirements/`. Regenerar con `./scripts/regenerar-requisitos.sh`.

## Pruebas

Prueba de punta a punta con dos procesos reales (`tests/e2e/`): uvicorn con 2 workers, una base
SQLite temporal y un SMTP de prueba. Verifica el límite por hora entre procesos, la idempotencia
(duplicados sin filas ni mails extra), que no hay "database is locked" y que los mails salen. Corre
dentro de `./scripts/ci.sh`. Para correrla sola, desde la raíz:
`.venv/bin/python -m pytest tests/e2e -q`.

La suite completa:

```bash
./scripts/ci.sh
```

Corre ruff (lint y formato), mypy en modo estricto y pytest. Usa datos ficticios; no toca el VPS
ni la base de datos real.

## Licencia

El código es software libre bajo la **GNU Affero General Public License v3.0 o posterior**
(`AGPL-3.0-or-later`); el texto está en `LICENSE`. Copyright (C) 2026 Madygraf y colaboradores.
Las marcas («MadyPack», logos), las fotos, el catálogo y las marcas de terceros **no** están
cubiertos por la licencia: ver `NOTICE` y `licencias/LEEME.md`.

El gate local (`./scripts/ci.sh`, vía `tests/unit/test_licencias.py`) verifica las cabeceras
`SPDX-License-Identifier: AGPL-3.0-or-later` y la compatibilidad de licencias de las dependencias.

## Cómo contribuir (DCO)

Cada colaborador conserva los derechos sobre su aporte y lo licencia bajo `AGPL-3.0-or-later`.
**No se pide cesión de derechos.** Cada commit lleva la línea `Signed-off-by` del
[Developer Certificate of Origin 1.1](https://developercertificate.org/), que certifica que
el autor tiene derecho a aportar ese código bajo la licencia del proyecto:

```bash
git commit -s -m "tipo(ámbito): descripción"
# agrega: Signed-off-by: Nombre Apellido <correo>
```

Un aporte cuyos commits no lleven `Signed-off-by` no se acepta.

## Estado

- Backend implementado y con tests. Ver `docs/referencia/contrato-api.md` para el contrato y los supuestos pendientes.
- El sitio envía a `/api/cotizaciones`, el único endpoint del formulario. No hay PHP en el repo.
