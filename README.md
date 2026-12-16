# www-madypack

Sitio de **MadyPack** (bolsas de papel, fábrica cooperativa en Garín, Buenos Aires).
Monorepo con el frontend estático y el backend FastAPI del formulario de cotización.

## Estructura

```
frontend/        Onepage estática tal cual está en el hosting. Sin cambios por ahora.
backend/         API FastAPI (capas domain, application, adapters, infrastructure)
  src/cotizaciones/
  tests/
  requirements.txt       dependencias de ejecución (pinneadas)
  requirements-dev.txt   dependencias de desarrollo y pruebas
  .env.example           variables de configuración, sin valores reales
scripts/
  ci.sh                  ruff, mypy y pytest (lo corre scripts/ci-todos.sh del repo padre)
  lib/venv.sh            helper compartido: detecta Python 3.12+ y prepara backend/.venv
run.sh / run.ps1 Arranque del backend (Linux/macOS y Windows)
docs/
  contrato-api.md        contrato del formulario, decisiones del dueño y supuestos
datos/           base SQLite local (ignorada por git, fuera de frontend/)
```

## Cómo correrlo

Requisitos: Python 3.12 o superior.

- Linux / macOS: `./run.sh` (desarrollo) o `./run.sh prod --puerto 8000`.
- Windows (PowerShell): `.\run.ps1` o `.\run.ps1 -Modo prod -Puerto 8000`.

El script crea `backend/.venv`, instala las dependencias solo si cambiaron y copia
`backend/.env.example` a `backend/.env` si no existe. Después arranca uvicorn en `127.0.0.1`.

- `dev`: recarga automática y sirve `frontend/` desde FastAPI (en `http://127.0.0.1:8000/`).
- `prod`: sin recarga. El frontend lo sirve Apache (ver abajo). Exige `SECRETO_IP` en `backend/.env`.

Rutas útiles con el backend levantado:

- `GET /api/health`: estado del servicio.
- `GET /api/medidas`: catálogo del formulario (medidas, manijas, papeles, logos, cantidad mínima).
- `POST /api/cotizaciones`: recibe el formulario (`multipart/form-data`).

## Configuración

Todo se configura con variables de entorno o `backend/.env`. La lista completa y comentada está en
`backend/.env.example`. Nunca se guardan secretos en el repo.

Los puntos principales:

- `MAIL_HABILITADO=false` por defecto. Con `false` la cotización se guarda y el mail queda
  "pendiente" (en el log queda constancia).
- `SMTP_*`, `MAIL_REMITENTE`, `MAIL_DESTINO`: correo por SMTP autenticado.
  - Remitente y usuario: `cotizacion@madypack.com.ar` (decidido por el dueño). Destino provisorio: `contacto@madypack.com.ar`.
  - `SMTP_HOST` debe ser `<host-del-servidor>` (puerto 587, STARTTLS). El certificado TLS es de ese
    nombre (Let's Encrypt); con `mail.madypack.com.ar` la verificación TLS falla. No desactivar la verificación.
- `RUTA_BASE_DATOS`: SQLite fuera de `frontend/`.
- `SECRETO_IP`: clave para el hash de IP. Obligatoria en prod.
- `CONFIAR_PROXY=true` detrás de Apache, para leer la IP real del cliente.

## Probar el envío de correo

Manda **un** mail de prueba con datos ficticios a la casilla que indiques. Solo funciona con
`MAIL_HABILITADO=true` en `backend/.env`. No imprime credenciales.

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
- En Windows: `backend\.venv\Scripts\python -m infrastructure.operacion.reenviar_pendientes --confirmar`
  (desde `backend/`, con `PYTHONPATH=src`). `run.ps1` todavía no tiene el subcomando.

## Respaldar la base

Copia consistente de la base SQLite, aunque la app esté escribiendo. DevOps lo corre antes de cada despliegue:

```bash
./run.sh respaldar-base                       # guarda en backend/datos/respaldos/
./run.sh respaldar-base --destino /ruta/carpeta
```

- Usa la API de backup de SQLite (no copia el archivo en caliente). Verifica `integrity_check` antes de publicar.
- El archivo sale con permisos 600 y nombre con fecha (`madypack-AAAAMMDD-HHMMSS.db`). No pisa respaldos existentes.
- La salida muestra solo la ruta y el conteo de cotizaciones. Nunca datos personales.
- Código de salida: 0 ok, 1 no se pudo respaldar (base inexistente, integridad fallida, sin permisos).

## Producción (decidido por el dueño: Apache sirve el frontend y hace proxy de la API)

```apache
DocumentRoot /ruta/a/frontend
ProxyPass        /api/ http://127.0.0.1:8000/api/
ProxyPassReverse /api/ http://127.0.0.1:8000/api/
```

Con `ENTORNO=prod`, `SERVIR_FRONTEND` queda en false. El backend escucha solo en `127.0.0.1`.

## Ramas y despliegue

- `develop`: rama de trabajo. Cada push corre el CI (`.github/workflows/ci.yml`) y arma el paquete del
  commit exacto. Su despliegue a **staging** (staging.madypack.com.ar) está diseñado, pero **no activo**.
- `main`: producción futura (madypack.com.ar). **No hay despliegue a producción diseñado todavía**;
  producción sigue siendo WordPress.
- El borrador de despliegue (instalador, unidad systemd, vhost de ejemplo, clave restringida) está en
  `deploy/`. Ver `deploy/LEEME.md`: qué prepara DevOps, qué se probó y qué no está verificado.
- `/api/health` devuelve el commit desplegado (`COMMIT` o el archivo `VERSION` del paquete).

## Despliegue (staging, borrador)

- Transporte: un stream por stdin al wrapper forzado (`deploy/wrapper-ssh.sh`) y el instalador
  `deploy/instalar.sh` como root. Detalle y requisitos del servidor en `deploy/LEEME.md`.
- Dependencias de Python con hashes: `backend/requirements*.txt`. Regenerar con
  `./scripts/regenerar-requisitos.sh`. Se instalan con `--only-binary=:all: --require-hashes`.
- Staging corre con dos workers. El límite por hora y la idempotencia son atómicos en SQLite.

## Pruebas

Prueba de punta a punta con dos procesos reales (`backend/tests/e2e/`): uvicorn con 2 workers, una base
SQLite temporal y un SMTP de prueba. Verifica el límite de 6 por hora entre procesos, la idempotencia
(duplicados sin filas ni mails extra), que no hay "database is locked" y que los mails salen. Dura unos
2 segundos y corre dentro de `./scripts/ci.sh`. Para correrla sola, desde `backend/`:
`.venv/bin/python -m pytest tests/e2e -q`.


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

El gate local (`./scripts/ci.sh`, vía `backend/tests/test_licencias.py`) verifica las cabeceras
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

- Backend implementado y con tests. Ver `docs/contrato-api.md` para el contrato y los supuestos pendientes.
- El frontend envía a `/api/cotizaciones`, el único endpoint del formulario. No hay PHP en el repo.
- Sin remoto: el nombre del repo en GitHub lo decide el dueño.
