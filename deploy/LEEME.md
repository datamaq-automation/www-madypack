# Despliegue a staging y a producción

Estado: **producción está en vivo desde el 05/11/2026.** Este repo no despliega nada solo: cada despliegue lo
dispara una persona desde Actions. `.github/workflows/ci.yml` solo verifica y arma el paquete; no tiene job de despliegue.

- `develop` → staging.madypack.com.ar. Está desplegado y se actualiza a mano: no hay despliegue automático.
- `main` → madypack.com.ar. Desde el 14/12/2026 se despliega **a mano desde Actions** (`desplegar-produccion.yml`);
  `scripts/desplegar-produccion.sh` queda como respaldo local. Ver "Despliegue a producción" (más abajo). El corte de vhost se hizo el 05/11/2026 y el WordPress anterior se
  retiró ese día. `main` se actualiza con un commit de merge desde `develop` (no por fast-forward: `main` tiene commits de merge de PR que `develop` no tiene, p. ej. #64, #67, #92 y #96).
- Para comprobar un sitio después de cualquier cambio: `scripts/verificar-sitio.sh` (ver "Verificación automática").

## Primer despliegue manual

Objetivo: validar toda la cadena (paquete, wrapper, instalador, systemd, Apache) antes de automatizarla.
Se hace desde la PC del dueño o de DevOps, con los scripts del repo (`scripts/`). No necesita Actions.

**1. Preparar el paquete (en la PC, con el árbol limpio).**

```bash
git status                       # debe quedar limpio
scripts/empaquetar.sh            # HEAD; o: scripts/empaquetar.sh <commit>
```

Deja `salida-despliegue/madypack-backend-<commit>.tar.gz` y su `.sha256` (la carpeta está ignorada por git).
Es el mismo contenido que arma el job `paquete` del CI (lista de archivos y contenido idénticos, verificado
contra el artefacto del CI de un commit; los bytes del `.tar.gz` pueden diferir por las marcas de tiempo de gzip,
y el instalador verifica el SHA del paquete que recibe, así que no hay problema).

**Instalador del paquete (Issue #68).** El paquete trae `instalador.sha256` (sha256 de `deploy/instalar.sh` de ese
commit) y el script lo imprime en la salida como «SHA256 instalador». Ese valor es el que DevOps compara con
`/usr/local/sbin/madypack-install` (o `madypack-staging-install`) antes de reemplazarlo. Verificación de solo lectura:
`sha256sum /usr/local/sbin/madypack-install` debe dar el mismo valor. Si no coincide, primero se actualiza el
instalador del servidor (bloque manual por release, con OK del dueño) y después se aplica el Include de CSP
(`MADY_CSP_CONF`, issue #275). Ningún release cambia el instalador del servidor solo.

**2. Enviar por un solo stream (en la PC).** La llave y el `known_hosts` los pasa el dueño; el script no los crea
ni los guarda, y no imprime la llave. La llave debe ser de permisos 600.

**Paso obligatorio antes de enviar: el instalador del servidor tiene que ser el de este commit.** `desplegar-staging.sh`
exige `--sha256-instalador` y corre `verificar-instalador.sh` solo (Issue #68); sin el valor o con uno que no coincide,
no envía nada. DevOps informa el SHA256 del instalador instalado (solo lectura, con
`sha256sum /usr/local/sbin/madypack-staging-install`) y se verifica contra `deploy/instalar.sh` del commit:

```bash
scripts/verificar-instalador.sh --commit <COMMIT> --sha256 <SHA256_DEL_SERVIDOR>
```

Si no coincide (o el archivo no existe), DevOps copia `deploy/instalar.sh` del commit a
`/usr/local/sbin/madypack-staging-install` (root:root 0755, con OK del dueño) y se vuelve a verificar. Recién ahí se envía.

```bash
scripts/desplegar-staging.sh salida-despliegue/madypack-backend-<commit>.tar.gz \
  --llave RUTA_DE_LA_LLAVE --known-hosts RUTA_DEL_KNOWN_HOSTS \
  --host HOST_DE_STAGING --puerto PUERTO_SSH --sha256-instalador <SHA256_DEL_SERVIDOR>
```

El script verifica el SHA256 antes de enviar. Muestra solo la salida del instalador y su código de salida
(0 = OK; 1 = el chequeo falló y se revirtió; 2 = argumentos o paquete inválidos, no se envió nada).

**3. Respaldar la base ANTES de desplegar (solo staging, como `madypack-staging`; en producción ver «Respaldo manual» en la sección de respaldo).** Con el venv y el
`PYTHONPATH` del release actual, el mismo comando que `./run.sh respaldar-base`:

```bash
cd /opt/apache/staging-madypack/current/backend
PYTHONPATH=src /opt/apache/staging-madypack/venv/bin/python -m infrastructure.operacion.respaldar_base \
  --destino /var/lib/madypack-staging/respaldos
```

**4. Verificar en el servidor.**

```bash
readlink /opt/apache/staging-madypack/current        # debe apuntar a releases/<commit>
systemctl status staging-madypack.service             # active (running)
```

Verificar la salud por HTTPS. Staging no tiene Basic Auth (verificado por DevOps el 11/12/2026): `/api/health` responde
200 sin credenciales, tanto por loopback como por Cloudflare.

```bash
curl -fsS https://staging.madypack.com.ar/api/health | grep -o '"commit":"[0-9a-f]*"'
```

El `commit` que devuelve debe ser el del paquete enviado. Además, un GET a `/api/cotizaciones` debe responder desde el backend con `303`:

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://staging.madypack.com.ar/api/cotizaciones
```

**Rollback (si algo sale mal).** Activa un release que ya está en `releases/` (el instalador conserva los últimos
`MADY_CONSERVAR`, tres por defecto). Lo ejecuta DevOps con sudo, porque el forced command no hace rollback.

```bash
sudo /usr/local/sbin/madypack-staging-install --revertir <COMMIT_ANTERIOR>
```

Sale con 0 si el release anterior quedó activo y responde con su commit en `/api/health`; con 1 si no hay ese
release o el chequeo falló (revisar el servicio a mano). Requiere que la copia instalada en `/usr/local/sbin`
sea la versión con `--revertir` (copiar otra vez `deploy/instalar.sh` si hace falta).

### Checklist de la prueba de rollback en staging

**Estado: pendiente de ejecución, con OK previo del dueño.** La corre el dueño como root, con la hoja de DevOps. Esto no
se corrió. Es una prueba en el servidor de staging (reinicio de `staging-madypack.service`); no se hace en producción ni desde el agente de la
orquestación. Las pruebas con dobles de `systemctl` y `/api/health` están en `backend/tests/deploy/test_instalar.py`
(`test_revertir_*`) y no reemplazan esta prueba real.

Antes de empezar (la ruta `/opt/apache/staging-madypack` es la de `MADY_RAIZ` en el ejemplo del instalador; DevOps la confirma):

1. Confirmar que hay dos releases presentes: `ls /opt/apache/staging-madypack/releases` (el de `current` y uno anterior).
   Si no hay un release anterior, no se hace la prueba: primero se instala uno con `develop` como paso normal.
2. Anotar el release activo: `readlink /opt/apache/staging-madypack/current` y el commit que responde
   `curl -4 -s https://staging.madypack.com.ar/api/health`.
3. Tener a mano el commit anterior (el que está en `releases/`), y el OK del dueño en la terminal de DevOps.

Pasos (comandos exactos, como root, sin sudo):

```bash
/usr/local/sbin/madypack-staging-install --revertir <COMMIT_ANTERIOR>
echo "exit=$?"
curl -4 -s https://staging.madypack.com.ar/api/health
readlink /opt/apache/staging-madypack/current
```

Criterio de salida:

- `exit=0` del instalador.
- `/api/health` responde `estado` ok y `commit` igual a `<COMMIT_ANTERIOR>`.
- `current` apunta a `releases/<COMMIT_ANTERIOR>`.
- Después, reinstalar el release más nuevo para dejar staging como estaba, y verificar de nuevo `/api/health` con el
  commit nuevo. Opción 1 (si el árbol de `<COMMIT_NUEVO>` sigue en `releases/`, sin volver a copiar el paquete):
  `/usr/local/sbin/madypack-staging-install --revertir <COMMIT_NUEVO>`. Opción 2 (flujo normal, exige el paquete en el
  buzón de `incoming`): `madypack-staging-install <COMMIT_NUEVO>`.

Si `exit=1` o `/api/health` no responde el commit esperado: no seguir, revisar `systemctl status staging-madypack.service`
y avisar a la orquestación con el registro.

Plantilla de registro (completar y pegar en el issue de la prueba):

```text
Fecha (dd/mm/aaaa):
Ejecutó (dueño como root, hoja de DevOps):
OK del dueño (fecha y dónde):
Commit de origen (COMMIT_NUEVO):
Commit de rollback (COMMIT_ANTERIOR):
exit de --revertir:
/api/health antes (commit):
/api/health después del rollback (commit y estado):
current apunta a:
Reinstalación del commit nuevo (exit y /api/health):
Resultado (OK / FALLA / PARCIAL):
Observaciones:
```

## Vhost de staging

La plantilla `deploy/vhost-staging.conf.ejemplo` es la que se entrega a DevOps. Decisiones:

- **Puerto 80** solo redirige a HTTPS. **Producción (madypack.com.ar) no se toca.**
- **Puerto 443**: `DocumentRoot /opt/apache/staging-madypack/current/frontend` con `Options -Indexes` y
  `AllowOverride None`. El `.htaccess` del frontend **se ignora a propósito**: es de otro hosting. Sus reglas que
  sí hacen falta están en el vhost: tipos MIME, compresión, caché y cabeceras. El forzado de HTTPS lo hace el puerto 80,
  y `datos/` no está bajo DocumentRoot.
- **Basic Auth** (`AuthName "Staging Madypack"`, `AuthUserFile /opt/apache/conf/auth/staging-madypack.htpasswd`) en
  el `Directory` (estáticos) y en un `LocationMatch "^/api/"` (URL que van al backend: un `Directory` no
  rige para ProxyPass).
- **Proxy**: `ProxyRequests Off`, `ProxyPreserveHost On`, `ProxyPass`/`ProxyPassReverse` de `/api/`
  hacia `http://127.0.0.1:8002` (misma ruta), y `RequestHeader set X-Forwarded-Proto "https"`.
- **SSL**: `SSLEngine on` y los certificados de Cloudflare **se conservan del vhost real**; la plantilla no los copia.
- **Cabeceras** con `Header always set`: `X-Robots-Tag noindex,nofollow`, `X-Content-Type-Options nosniff`,
  `Referrer-Policy strict-origin-when-cross-origin`, `X-Frame-Options SAMEORIGIN` y `Permissions-Policy`. Pisan las
  del backend sin duplicarlas.
- **Módulos**: la plantilla pide `mod_ssl`, `mod_proxy`, `mod_proxy_http`, `mod_headers`, `mod_auth_basic`,
  `mod_authz_user`. Los bloques de `mod_mime`, `mod_deflate` y `mod_expires` van dentro de `IfModule`: si no están
  cargados, no hacen nada y no rompen el arranque.

**Qué hace el `.htaccess` que ya no se lee y cómo lo cubre el vhost:**

| Regla del `.htaccess` | En el vhost |
|---|---|
| Tipos MIME: webp, woff2, svg, webmanifest | `AddType` en `IfModule mod_mime`. `image/webp` y `font/woff2` están en el `mime.types` de referencia; `image/svg+xml` también; `application/manifest+json` se agrega explícito |
| Compresión (`DEFLATE`) | `AddOutputFilterByType` en `IfModule mod_deflate`, global |
| Caché (`ExpiresByType`) | Dentro del `Directory` del frontend (no en las respuestas del backend, que llevan `no-store`) |
| Cabeceras de seguridad | `Header always set` |
| Forzar HTTPS | Puerto 80 con `RedirectPermanent` |
| Proteger `datos/` | No aplica: `datos/` queda fuera de `current/frontend` |

Sin Apache en esta PC no se corrió `httpd -t` sobre la plantilla. La sintaxis es la de Apache 2.4 y hay que validarla en
el servidor antes de recargar (`/opt/apache/bin/httpd -t`).

**Qué NO está verificado con este procedimiento:** el sudoers real (`visudo -cf`), la `authorized_keys` real
con el `command=`, el `sshd` con la configuración final, Apache con `remoteip` y el ProxyPass de `/api/`,
y el arranque de systemd con `ProtectSystem=full`. Son los puntos que este primer despliegue tiene que validar.
Del vhost: que `httpd -t` acepte la plantilla con los módulos reales del servidor; que el `LocationMatch` pida el
Basic Auth también para `/api/`; que los MIME, la compresión y la caché se vean en las respuestas
reales (cabeceras `Content-Type`, `Content-Encoding` y `Cache-Control` de un GET a un `.webp` y a `/`); que la
redirección del puerto 80 lleve a HTTPS; y que las cabeceras de seguridad aparezcan en las respuestas del backend.

## Despliegue a staging (manual desde Actions)

El despliegue a staging se dispara **a mano**: en GitHub, Actions → «desplegar a staging» → Run workflow, sobre la rama `develop`. El archivo es `.github/workflows/desplegar-staging.yml` y tiene un único disparador: `workflow_dispatch`. No hay disparo por `push` ni por `pull_request`.

Qué hace, en orden:

1. Job `rama`: falla si la referencia no es `refs/heads/develop`.
2. Job `ci`: llama a `ci.yml` (ruff, mypy, pytest, eslint, htmlhint, pip-audit y gitleaks) sobre el commit de `develop`.
3. Job `paquete`: arma `madypack-backend-<commit>.tar.gz` y su `.sha256` con `git archive` y `VERSION`, igual que en `ci.yml`.
4. Job `desplegar`: corre en el environment `staging`. Verifica que el instalador de staging sea el de `deploy/instalar.sh` de ese commit, envía el paquete por stdin al wrapper forzado del servidor con `StrictHostKeyChecking=yes`, borra la llave y, como último paso, comprueba que `https://staging.madypack.com.ar/api/health` contenga el commit y que `/` responda 200 (hasta 6 intentos, con 5 s de espera).

**Aprobación del dueño.** El environment `staging` tiene como revisor al dueño. Hasta que lo apruebe, el job `desplegar` queda esperando y no tiene acceso a los secretos. El environment solo admite la rama `develop`.

**Variable y secretos** (se cargan en GitHub, no en el repo):

- Variable `STAGING_INSTALADOR_SHA256`: el `sha256sum` del instalador instalado en el servidor de staging. Tiene que coincidir con `deploy/instalar.sh` del commit. Sin la variable, o si no coincide, el job se corta antes del `ssh`.
- Secretos del environment `staging`:
  - `STAGING_SSH_KEY`: llave privada ed25519 de la cuenta `deploy-madypack-staging`. La pública está en `authorized_keys` del servidor, con la línea de `command=`.
  - `STAGING_HOST`: el host de staging.
  - `STAGING_PORT`: el puerto SSH del servidor.
  - `STAGING_HOST_KEY`: la línea de `known_hosts` del host, verificada contra su huella real antes de cargarla. El job usa `StrictHostKeyChecking=yes`: nunca `=no`.

**Rotar la llave:** generar una llave nueva, cambiar la línea de `authorized_keys` del servidor y el secreto `STAGING_SSH_KEY` en el mismo cambio, y borrar la llave anterior. Si el secreto y la línea no coinciden, el `ssh` falla y no se despliega nada.

**Alternativa local:** `scripts/desplegar-staging.sh` sigue existiendo para desplegar a mano desde una PC con su propia llave. No depende de GitHub Actions.

**Producción tiene su propio flujo.** Desde el 14/12/2026 se despliega desde Actions con `desplegar-produccion.yml` (ver la sección siguiente); `scripts/desplegar-produccion.sh` queda como respaldo local.

El paquete que llega al servidor es el del commit exacto de `develop`. La llave se escribe en un archivo 600 que se borra al final, y no se imprime en el log.

## Despliegue a producción (manual desde Actions)

La vía principal es el botón: en GitHub, Actions → «desplegar a producción» → Run workflow, sobre `main`. El archivo es `.github/workflows/desplegar-produccion.yml` y su único disparador es `workflow_dispatch`. No hay disparo por `push` ni por `pull_request`.

**Decisión del dueño (14/12/2026):** esto reemplaza la decisión del 05/11/2026, que dejaba producción solo con el disparador local. Ahora el botón es la vía principal y `scripts/desplegar-produccion.sh` queda como respaldo local.

**Aprobación:** el environment `produccion` tiene como único revisor requerido a `datamaq-automation` (el dueño), con `prevent_self_review: false`: el dueño aprueba sus propias corridas.

Qué hace, en orden:

1. Job `compuertas`: falla si la referencia no es `refs/heads/main`, o si HEAD no tiene una **etiqueta anotada** `vYYYY.MM.DD` (o `vYYYY.MM.DD-N`). Hay que etiquetar el commit antes de disparar.
2. Job `ci`: llama a `ci.yml` sobre ese commit.
3. Job `paquete`: arma `madypack-backend-<commit>.tar.gz` y su `.sha256`, igual que en staging.
4. Job `desplegar`, en el environment `produccion`: verifica el instalador contra `PROD_INSTALADOR_SHA256`, comprueba la línea base del sitio con `scripts/verificar-sitio.sh --produccion`, envía el paquete por stdin al wrapper con `StrictHostKeyChecking=yes`, borra la llave y, al final, verifica el sitio hasta 6 veces con 10 s de espera. Si la verificación falla, el job termina con «desplegado; decidir rollback (madypack-install --revertir)».

Nota: `/api/health` de producción da 403 desde afuera, a propósito. El commit lo confirma la salida del instalador en el log del job.

**Aprobación del dueño.** El environment `produccion` tiene como revisor al dueño y solo admite `main`. Hasta que lo apruebe, el job `desplegar` queda esperando y no tiene acceso a los secretos.

**Variable y secretos** (se cargan en GitHub, no en el repo):

- Variable `PROD_INSTALADOR_SHA256`: el `sha256sum` de `/usr/local/sbin/madypack-install` en el servidor. Tiene que coincidir con `deploy/instalar.sh` del commit. Sin la variable, o si no coincide, no se envía nada.
- Secretos del environment `produccion`:
  - `PROD_SSH_KEY`: llave privada ed25519 de la cuenta `deploy-madypack`. La pública está en `authorized_keys` del servidor, con la línea de `command=`.
  - `PROD_HOST`: el host de producción.
  - `PROD_PORT`: el puerto SSH del servidor.
  - `PROD_HOST_KEY`: la línea de `known_hosts` del host, verificada contra su huella real antes de cargarla. El job usa `StrictHostKeyChecking=yes`: nunca `=no`.

**Rotar la llave:** generar una llave nueva, cambiar la línea de `authorized_keys` del servidor y el secreto `PROD_SSH_KEY` en el mismo cambio, y borrar la anterior. Si el secreto y la línea no coinciden, el `ssh` falla y no se despliega nada.

**Respaldo local:** `scripts/desplegar-produccion.sh`, con la llave en la PC del dueño, sigue disponible si GitHub Actions no sirve. Su procedimiento está en la sección siguiente.

## Respaldo local: despliegue a producción (disparador local)

Este texto describe el respaldo local.

**Antecedente:** decisión original del dueño (05/11/2026): producción se despliega con un **disparador local**, no con GitHub Actions. Esa decisión la reemplazó la del dueño del 14/12/2026 (ver «Despliegue a producción», más arriba): desde entonces el botón de Actions es la vía principal y este respaldo queda por si Actions no sirve. En el 05/11/2026 no había llaves de producción en GitHub (RFC #1 §7): el repo era de una cuenta personal, todo colaborador tenía escritura completa y el plan gratuito no permitía proteger `main` ni exigir aprobación.

**Estado actual (17/12/2026):** las llaves `PROD_SSH_KEY`, `PROD_HOST`, `PROD_PORT` y `PROD_HOST_KEY` están en el environment `produccion` de GitHub, con el dueño como revisor requerido y la rama limitada a `main`. Esto se verificó por nombres (solo lectura). El job de Actions se evaluó y se retiró
(vive en la historia: `9302816`, retirado en `6ca1fc0`). Estado al 05/11/2026: se desplegó cuatro veces a producción
(`f143a07`, `829c117`, `538a626` y `ddb93e3`), el instalador terminó bien en las cuatro y DevOps verificó cada release (`current`,
servicio activo, `/api/health` con el commit). Ese mismo día se hizo el corte (sección siguiente): `madypack.com.ar` sirve
el release activo. Antes del corte, instalar un release no cambiaba lo que ve el público; desde el corte, **cada despliegue
de `main` cambia el sitio público**.

**Cómo se dispara.** Lo corre el dueño en su PC, con la llave de la cuenta `deploy-madypack` (la copia local; también hay llaves en el environment `produccion`, ver el estado actual arriba):

```bash
scripts/desplegar-produccion.sh --llave RUTA --known-hosts RUTA --host HOST --puerto PUERTO \
  --sha256-instalador SHA256_DEL_SERVIDOR [--commit HASH40] [--artefacto-ci] [--simular]
```

**Modo por defecto (CI de GitHub apagado).** El CI de GitHub Actions está desactivado por decisión del dueño
(22/11/2026), así que el script no pide ninguna corrida ni artefacto. En su lugar, la verificación es el CI local:
`scripts/ci.sh` sobre el commit exacto que se despliega. Para desplegar, HEAD tiene que estar en ese commit y el árbol
de trabajo tiene que estar limpio (`--commit` distinto de HEAD se rechaza: hacer `git checkout` del commit antes).
El paquete lo arma `scripts/empaquetar.sh` desde ese commit (mismo formato que el job `paquete` del CI). No necesita `gh`.
`--artefacto-ci` conserva el modo anterior (corrida verde de `ci.yml` y artefacto del CI); solo sirve si el workflow
vuelve a estar activo.

> **Ruta del instalador en producción:** es `/usr/local/sbin/madypack-install`, la única que autoriza el sudoers de
> `deploy-madypack` (`deploy/sudoers.produccion.ejemplo`). `/usr/local/sbin/madypack-staging-install` es solo de staging:
> no sirve para producción, aunque sea una copia del mismo `deploy/instalar.sh`. Al pedirle a DevOps el SHA256 o la
> actualización del instalador, nombrar siempre la ruta completa.

**Paso obligatorio: el instalador de producción tiene que ser el de `deploy/instalar.sh` del commit.** El instalador no
se copia solo al servidor: si cambió en el repo desde el último despliegue y quedó la versión vieja, el release nuevo se
instalaría con reglas viejas. DevOps informa el SHA256 del instalador instalado (solo lectura, con
`sha256sum /usr/local/sbin/madypack-install`) y se pasa como `--sha256-instalador`. Sin ese flag el script no arranca.
Si no coincide, el script se niega antes de bajar el artefacto y no envía nada. Para corregirlo, DevOps copia
`deploy/instalar.sh` del commit a `/usr/local/sbin/madypack-install` (root:root 0755, con OK del dueño) y se vuelve a correr.
La comprobación en sí está en `scripts/verificar-instalador.sh`, que también sirve para revisar a mano.

Corta en el primer problema, en este orden:
1. Trae `origin/main` y resuelve el commit (por defecto, la punta de `origin/main`).
2. Exige que el commit **pertenezca a `origin/main`**: nunca una rama de trabajo.
3. Exige que el **instalador instalado en el servidor** sea el de `deploy/instalar.sh` de ese commit (paso obligatorio, arriba).
4. Exige que el **CI local** (`scripts/ci.sh`) salga en verde sobre ese commit: HEAD en el commit y árbol limpio.
   Con `--artefacto-ci`, en cambio, exige que el **CI de GitHub** (push a `main`) de ese commit haya terminado **en verde**
   y baja su artefacto (se conserva 14 días).
5. Arma el paquete del commit con `scripts/empaquetar.sh` (o baja el artefacto, con `--artefacto-ci`) y verifica su SHA256.
6. Muestra qué va a desplegar y pide escribir `DESPLEGAR`.
7. Lo envía con `scripts/desplegar-staging.sh --cuenta deploy-madypack`, por un solo stream, con
   `StrictHostKeyChecking=yes` y el `known_hosts` que se le pasa (verificar su huella antes de usarlo).

`--simular` hace los pasos 1 a 5 y muestra lo que haría, sin pedir confirmación ni conectarse. Códigos de salida:
0 desplegado; 1 el instalador del servidor falló (se revierte solo); 2 argumentos o compuertas (no se envió nada);
3 el dueño no confirmó.

**Qué pasa en el servidor.** El stream entra por `deploy-madypack` -> forced command (wrapper) -> `sudo` acotado -> instalador:
verifica el SHA256, instala, reinicia **solo** `madypack.service`, espera que `/api/health` devuelva el commit nuevo y, si
falla, vuelve al release anterior. Es la misma cadena que staging, con otros nombres.

**Mismo script, otro nombre.** `instalar.sh` toma su configuración de `/etc/<nombre sin -install>/instalar.env`:
instalado como `madypack-staging-install` lee `/etc/madypack-staging/instalar.env`; como `madypack-install`, lee
`/etc/madypack/instalar.env`. No se edita el script: el SHA256 sigue siendo el del commit.

| Concepto | Staging | Producción |
|---|---|---|
| Cuenta de despliegue | `deploy-madypack-staging` | `deploy-madypack` |
| Incoming | `/var/lib/deploy-madypack-staging/incoming` | `/var/lib/deploy-madypack/incoming` |
| Wrapper | `/usr/local/sbin/deploy-madypack-staging-ssh-wrapper` | `/usr/local/sbin/deploy-madypack-ssh-wrapper` |
| Instalador | `/usr/local/sbin/madypack-staging-install` | `/usr/local/sbin/madypack-install` |
| Configuración | `/etc/madypack-staging/instalar.env` | `/etc/madypack/instalar.env` |
| Raíz de releases | `/opt/apache/staging-madypack` | `/opt/apache/madypack` |
| Servicio | `staging-madypack.service` | `madypack.service` |
| Puerto (loopback) | `8002` | `8001` |
| sudoers | `/etc/sudoers.d/deploy-madypack-staging` | `/etc/sudoers.d/deploy-madypack` |
| Plantillas | `*.ejemplo` | `authorized_keys.produccion.ejemplo`, `sudoers.produccion.ejemplo`, `instalar.env.produccion.ejemplo` |
| Quién lo dispara | el job de `ci.yml` en cada merge a `develop` | el dueño, a mano, con su llave local |

`test_produccion_ejemplos.py` exige que `authorized_keys` y `sudoers` de producción sean los de staging con estos nombres,
así que lo probado para staging (sudoers, forced command, wrapper) vale para producción.

**La llave.** Par ed25519 exclusivo de producción. La privada vive **solo** en la PC del dueño (permisos 600): nunca en
GitHub, ni en un chat, ni en el repo. La pública está en el `authorized_keys` del servidor, con el `command=` fijo. Si se
pierde la privada: generar otro par y pedir a DevOps que reemplace la línea de `authorized_keys`. Desplegar desde otra
máquina exige copiar la privada de forma segura: decisión del dueño.

**Estado del servidor (preparado por DevOps con OK del dueño, 05/11/2026).** Cuenta `deploy-madypack`, bloque
`Match User` en `sshd`, `madypack-install` y `deploy-madypack-ssh-wrapper` en `/usr/local/sbin`, `/etc/madypack/instalar.env`,
sudoers acotado al instalador y `authorized_keys`. La contraseña SMTP está cargada en `/etc/madypack/produccion.env`
(root:root 0600; la cargó el dueño por ssh, sin pasarla por el chat) y el envío real se probó con `probar-correo`.
`madypack.service` está habilitado: **el instalador solo hace `restart`**, que lo arranca pero no lo habilita, así que en
una primera instalación (o en otro servidor) DevOps tiene que correr `systemctl enable madypack.service` una vez; si no,
tras un reinicio del VPS el sitio quedaría caído.

**Rollback.** El instalador conserva los últimos `MADY_CONSERVAR` releases. DevOps, con sudo:

```bash
sudo /usr/local/sbin/madypack-install --revertir <COMMIT_ANTERIOR>
```

**Qué se verificó.** `desplegar-produccion.sh` se prueba con `ssh` doble, `gh` doble y `ci.sh` doble sobre un repo real de
prueba (`backend/tests/deploy/test_desplegar_produccion.py`): el modo por defecto (paquete local, compuertas de `ci.sh`,
árbol limpio, HEAD, instalador, confirmación y el paquete enviado) y el modo `--artefacto-ci`. Antes, con `gh` y `ssh` dobles, y después con
tres despliegues reales (05/11/2026): sudo, instalador, arranque de `madypack.service` y el cambio atómico de `current`
entre releases funcionaron en producción. **Qué NO está probado:** el rollback automático del instalador en producción (se
probó con dobles de `systemctl`; en el servidor real nunca falló un despliegue).

**Si más adelante hay una organización con roles de solo lectura** (Issue #21) o un plan que proteja ramas, se puede volver
al despliegue automático restaurando el job desde la historia (`git show 9302816`) y reabriendo la decisión del RFC #1 §7.

## Corte de madypack.com.ar (cambio de vhost)

Es **el único paso que cambia lo que ve el público**, y es independiente del despliegue: desplegar deja el release listo
en `/opt/apache/madypack`; el corte hace que `madypack.com.ar` lo sirva en lugar de WordPress. Lo hace DevOps, con OK
previo y explícito del dueño, usando `deploy/vhost-produccion.conf.ejemplo`. Después del corte, cada despliegue de `main`
(con `scripts/desplegar-produccion.sh`) cambia el sitio público.

**Estado: HECHO el 05/11/2026** (DevOps, con OK del dueño), con el release `538a626`. El vhost anterior quedó respaldado como
`madypack.com.ar.conf.bak-corte-20261105_1158`. Verificado por DevOps y desde afuera con `curl -4`: portada 200 con las
cabeceras de seguridad y sin `X-Robots-Tag`; `http://` -> 301 a `https://madypack.com.ar/`; `/contacto/` y `/quienes-somos/`
-> 301; `/prize` y `/wp-json/` -> 410; `robots.txt` y `sitemap.xml` 200; `/api/health` desde afuera -> 403 y local -> 200; los
atajos del panel, `/staging` y `/testing` siguen andando. Ese día se vieron tres defectos, corregidos en las plantillas de
este repo (#58) y **aplicados en el servidor el 05/11/2026 por la tarde** (DevOps, con el release `ddb93e3`): las URL `.php`
respondían **503** (el Apache del panel de hosting las manda a un FastCGI inactivo; ahora la regla de redirecciones les da 410), `www`
respondía 200 en vez de redirigir al apex (ahora redirige con 301) y en los 301 con `?gclid=` o `?utm_*` la consulta quedaba
después del ancla (`/#contacto?gclid=X`, donde las campañas la pierden; ahora queda antes: `/?gclid=X#contacto`). Respaldos
de ese cambio: `redirecciones-madypack.conf.bak-20261105` y `madypack.com.ar.conf.bak-20261105`. Verificado con
`scripts/verificar-sitio.sh https://madypack.com.ar --produccion`: 37 correctas, 0 con falla, código 0.

**Precondiciones (todas, antes de tocar el vhost).**
1. Hay un primer despliegue sano: `readlink /opt/apache/madypack/current` apunta al commit esperado,
   `systemctl status madypack.service` está activo y `curl -s http://127.0.0.1:8001/api/health` devuelve ese commit.
2. Contraseña SMTP cargada y prueba de envío a una casilla propia del dueño con código 0.
3. Respaldo completo del WordPress (cuenta `<cuenta-del-hosting>`, a confirmar antes de tocar) **con restauración probada**.
4. El archivo de redirecciones está en la ruta del `Include` (a confirmar por DevOps; por defecto
   `/opt/apache/conf/redirecciones-madypack.conf`), armado con `deploy/redirecciones-apache.conf.ejemplo` **en la versión
   con barra inicial (PR #53)**: la anterior no funciona dentro de un VirtualHost.
5. Ensayo en el vhost `prueba-corte.madypack.com.ar` (solo localhost, hacia el puerto 8001), con
   `curl --resolve prueba-corte.madypack.com.ar:443:127.0.0.1`: portada, `/contacto/` -> 301 a `/#contacto`,
   `/quienes-somos/` -> 301 a `/`, `/prize` y `/wp-json/` -> 410, `/robots.txt` y `/sitemap.xml`, y el formulario
   (`POST /api/cotizaciones` con `Accept: application/json`).
6. Regla operativa del panel (confirmada por DevOps): El panel de hosting administra los vhosts de `/opt/apache/conf/vhosts/` y **puede
   sobrescribir `madypack.com.ar.conf`** si alguien cambia ese dominio desde su interfaz web (versión de PHP, certificados
   SSL, opciones de redirección). Después del corte **no se toca ese dominio desde el panel**: si pasara, se perdería la
   configuración del sitio nuevo hasta restaurarla (el WordPress ya no está para volver a mostrarse). El staging se mantiene
   igual, editado a mano. La plantilla de este repo y los respaldos del vhost permiten reponerlo.
7. Decisiones del dueño (resueltas el 05/11/2026): `/api/health` **solo local** (se descomenta el bloque `<Location
   "/api/health">` de la plantilla); campañas de Google Ads **pausadas el día del corte** y se reactivan cuando sus URL
   finales apunten al sitio nuevo; los IDs de GA4 y Meta **no bloquean el corte**: sin ellos la medición queda apagada (no
   se carga nada) y se activa después con un cambio en `frontend/index.html` (`MP_MEDICION`) y un despliegue (#51).

**Pasos (DevOps).** Con `curl -4 -sI https://madypack.com.ar/` antes y después de cada uno.
1. Respaldar el vhost actual: `cp -p <vhost de madypack.com.ar> <vhost>.bak-<fecha>`.
2. Armar el vhost nuevo desde la plantilla **conservando** del vhost actual lo que lista su encabezado: las líneas SSL y
   `<IfDefine SSL>`, `ServerAdmin`, los logs de domlogs, `RewriteOptions inherit`, los atajos del panel (`/webmail` y
   similares) y las redirecciones `/staging/` y `/testing/`. No se copian `DocumentRoot`, `SuexecUserGroup` ni
   `ScriptAlias /cgi-sys/`. En el bloque 443 el `<Directory>` lleva `Require all granted` (el ensayo en `prueba-corte` lo
   deja restringido a localhost), y se descomenta el bloque de `/api/health` (decisión del punto 7). Validar:
   `/opt/apache/bin/httpd -t`.
3. Recargar con `systemctl reload httpd` (recarga elegante, sin cortar conexiones).
4. Verificar desde afuera: portada 200 con las cabeceras de seguridad y **sin** `X-Robots-Tag`, las redirecciones del paso 5
   de arriba, `/robots.txt` sin `Disallow: /`, `http://` -> 301 al apex, `www` -> 301 al apex, `/api/health` -> 403 desde
   afuera y 200 en `127.0.0.1:8001`, cualquier `.php` -> 410, y un envío real del formulario. El dueño purga la caché de
   Cloudflare en el panel y vigila los logs de 5xx unos minutos (los bots que buscan `/xmlrpc.php` o `/wp-login.php`
   daban 503 antes de la regla del `.php`; ahora dan 410).

### Verificación de indexación (INDEXABLE)

Después de cada despliegue a producción (solo lectura, sin valores de secretos):

1. En la salida del despliegue, buscar la línea `indexación generada: INDEXABLE=<valor> en …` (la imprime
   `infrastructure.operacion.indexacion`). En producción tiene que decir `true` (`deploy/instalar.env.produccion.ejemplo`).
   `false` o ausencia de la línea es un fallo: el instalador toma `false` si la variable falta.
2. `curl -4 -s https://madypack.com.ar/robots.txt`: sin `Disallow: /` bajo `User-agent: *`. Solo puede haber bloqueos por bot.
3. `curl -4 -s -o /dev/null -w "%{http_code}\n" https://madypack.com.ar/sitemap.xml`: 200.
4. `curl -4 -s https://madypack.com.ar/ | grep -io '<meta name="robots"[^>]*>'`: `index, follow…`.

No se abre `instalar.env` (ni en el servidor ni en el repo) para verificar esto: alcanza con la línea del despliegue y lo público.

### Verificación automática

`scripts/verificar-sitio.sh` comprueba un sitio con pedidos GET de solo lectura (no envía formularios ni cambia nada) y sale
con 0 si todo coincide, con 1 si algo falla. Cada falla dice qué ruta y qué se esperaba. Se corre después de cualquier cambio
en el servidor o en las reglas, y después de cada despliegue:

```bash
scripts/verificar-sitio.sh https://madypack.com.ar --produccion      # producción: indexable, /api/health -> 403 desde afuera
scripts/verificar-sitio.sh https://staging.madypack.com.ar           # staging: debe mandar noindex
scripts/verificar-sitio.sh https://staging.madypack.com.ar --commit <sha>   # además exige ese commit en /api/health
```

En producción el commit en servicio no se puede leer desde afuera (`/api/health` es solo local); se ve con
`curl -s http://127.0.0.1:8001/api/health` en el servidor.

Espera, entre otras cosas: los 410 de WordPress y de todo `.php`, los 301 del mapa de redirecciones, que la consulta de los
anuncios (`?gclid=`, `?utm_*`) quede antes del ancla, que `www` redirija al dominio sin `www`, que el formulario apunte a
`/api/cotizaciones` y la indexación. Si cambian las redirecciones del repo, hay que cambiarlas también en el script. Una
conexión que tarda en abrirse se reintenta; si una falla aparece una sola vez y desaparece al repetir, es la red, no el sitio.

**Rollback.** El WordPress ya se retiró (su respaldo está en `/root/backup-madypack-wp-20261105/`, en el mismo disco del
servidor), así que restaurar el vhost del corte (`madypack.com.ar.conf.bak-corte-20261105_1158`) ya **no** devuelve el sitio
anterior. Para volver atrás: si el problema es un cambio de release, `instalar.sh --revertir` (ver "Rollback" más arriba); si es
un cambio en el vhost o en las redirecciones, restaurar el respaldo de ese cambio (por ejemplo los `.bak-20261105` de la tarde
del corte), `/opt/apache/bin/httpd -t` y `systemctl reload httpd`.

**Qué se verificó y qué no.** La plantilla se validó con `apache2 -t` (Apache 2.4.69 de Debian, certificado autofirmado y las
redirecciones reales incluidas), y las reglas de redirección (`.php` -> 410, `www` -> apex, consulta antes del ancla) se
probaron además con un Apache 2.4 real antes de aplicarlas. El 05/11/2026 DevOps las aplicó en el servidor del proveedor
(`/opt/apache/bin/httpd -t` dio `Syntax OK` y la recarga no dio errores) y `scripts/verificar-sitio.sh` dio 37 correctas y 0
con falla, tanto desde el servidor como desde afuera. Las líneas SSL, los alias y los atajos del panel del vhost real no se
copian de la plantilla: se conservan del vhost del proveedor.

### Formato de log con la IP de la conexión (`combined_cip`)

El access log de madypack escribe al final de cada línea la IP de la conexión (`%{c}a`). Existe para distinguir lo que llega por
Cloudflare de lo que llega directo a la IP del VPS: según DevOps, los puertos 80 y 443 están abiertos a todo internet, y con
`mod_remoteip` el campo `%h` muestra la IP real del visitante, así que el log de siempre no lo distingue. Lo aplicó DevOps el
09/11/2026, con OK del dueño.

- **Include:** `/opt/apache/conf.d/97-madypack-logformat.conf` (`root:root`, 644). La copia de referencia está en
  `deploy/97-madypack-logformat.conf.ejemplo`. Define el formato `combined_cip`: los mismos campos que `combined`, en el mismo
  orden, y `%{c}a` al final. No tiene secretos.
- **Vhost:** los dos `CustomLog` del access log de madypack (el del puerto 80 y el del 443) usan el apodo `combined_cip` en vez de
  `combined`. Es lo único que cambia en esas líneas; ruta y demás opciones quedan como las generó el panel. Los otros logs del vhost
  (error log y cualquier otro `CustomLog`) no se tocan. La plantilla `deploy/vhost-produccion.conf.ejemplo` no trae los
  `CustomLog` (se conservan del vhost real, ver "Corte") y lo deja anotado en su encabezado.
- **Quien lee el log:** el campo nuevo va al final, y el lector de mady-hub busca los campos de `combined` sin anclar el final de la
  línea, así que sigue funcionando. Las líneas escritas antes del cambio (anteriores a las 11:45 del 09/11/2026) y las copias rotadas
  viejas no traen el campo: quien lea el log tiene que tolerar que falte.
- **Orden de carga:** no importa. Con Apache 2.4.69 se probó el include antes y después del vhost, y el apodo se resuelve igual.

**El include tiene que existir.** Si un `CustomLog` nombra `combined_cip` y el include no está, `httpd -t` da `Syntax OK`, pero Apache
toma el apodo como texto y cada línea del access log sale como la palabra `combined_cip` (probado con Apache 2.4.69). El log quedaría
inservible, también para mady-hub, sin ningún aviso. Por eso la verificación del paso 5 de abajo no es opcional.

**Si el panel de hosting regenera el vhost.** El panel puede sobrescribir `madypack.com.ar.conf` (ver "Corte", punto 6). Si pasa, los dos `CustomLog`
vuelven a `combined`: el sitio y el log siguen válidos, pero el log deja de traer `%{c}a`. El include no se pierde: queda en `conf.d`,
sin uso. Para recuperar el campo (DevOps, con OK del dueño, porque es un cambio en el servidor), con `curl -4 -sI https://madypack.com.ar/`
antes y después:
1. Comprobar que el include sigue ahí: `ls -l /opt/apache/conf.d/97-madypack-logformat.conf` (`root:root`, 644). Si falta, volver a ponerlo
   desde `deploy/97-madypack-logformat.conf.ejemplo`.
2. Respaldar el vhost: `cp -p <vhost de madypack.com.ar> <vhost>.bak-<fecha>`.
3. En los dos `CustomLog` del access log de madypack (80 y 443), cambiar `combined` por `combined_cip`. Nada más.
4. `/opt/apache/bin/httpd -t` y `systemctl reload httpd`.
5. Verificar con una petición de prueba y mirar el access log de madypack (el que lee mady-hub, `/opt/apache/domlogs/<cuenta-del-hosting>-access_log`):
   `curl -4 -s -o /dev/null "https://madypack.com.ar/?prueba-cip=1"` y `grep prueba-cip <access log> | tail -n 1`. La línea tiene que ser la de
   siempre con una IP al final; si dice solo `combined_cip` o no tiene la IP, volver atrás.

**Rollback.** Restaurar el respaldo del vhost del paso 2 (o volver a poner `combined` en los dos `CustomLog`), `/opt/apache/bin/httpd -t` y
`systemctl reload httpd`. El include puede quedar: sin un `CustomLog` que lo nombre, no hace nada.

**Qué se verificó y qué no.** Con un Apache 2.4.69 de Debian y peticiones de prueba se vio que, con el include, la línea del log es la de
`combined` más la IP de la conexión; que sin el include el log sale como `combined_cip` (y `httpd -t` no avisa); y que el orden de carga no
importa. La prueba `backend/tests/deploy/test_logformat.py` ata el formato a `combined` + `%{c}a` y valida la línea con `apache2 -t`. No
se verificó en este repo qué hace el panel de hosting al regenerar el vhost: es lo que informó DevOps.

## Respaldo y restauración de la base (producción)
**Estado: PROPUESTA, sin aplicar en el servidor.** El 05/11/2026 DevOps confirmó que no hay ningún respaldo programado de
`/var/lib/madypack/madypack.db` (24 KB; disco al 81 %, 7,5 GB libres). Esta sección es lo que hay que instalar, con el OK del
dueño, y el procedimiento para volver atrás si la base se daña. La copia fuera del servidor ya está decidida (ver "Copia fuera del servidor"); también falta aplicarla.

**Respaldo manual antes de un despliegue a producción.** Se hace con la unidad, no llamando a `respaldar_base` a mano: sin `SECRETO_IP` falla, y el comando por defecto apunta a otra base.
```bash
systemctl start madypack-respaldo.service            # misma configuración que la copia programada
systemctl status madypack-respaldo.service --no-pager
ls -l /var/lib/madypack/respaldos                    # el archivo nuevo, permisos -rw-------
```
Si la unidad no está instalada, no se corre a mano: se instala primero con el OK del dueño.

**Qué hace.** Una vez por día, a las 03:30 (hora del servidor), `madypack-respaldo.service` corre
`infrastructure.operacion.respaldar_base --destino /var/lib/madypack/respaldos --conservar 14 --cifrar-para /etc/madypack/respaldo-age.pub --destino-cifrado /var/lib/madypack-cifrados`: copia consistente de la base
(API de backup de SQLite, con `integrity_check`), permisos 600, y deja los **14 más recientes**. Decisiones:
- **Carpeta fuera de los releases.** La carpeta por defecto del programa queda dentro del release y el instalador la borra al
  podar releases viejos.
- **Se poda por cantidad, no por antigüedad.** Si el respaldo falla varios días, los viejos no se borran solos; y no se poda
  nunca si el respaldo nuevo falló.
- **Solo toca archivos `madypack-AAAAMMDD-HHMMSS[-n].db`.** El resto de la carpeta no se toca. Los nombres llevan la hora UTC.
- **Copia cifrada.** Junto a cada respaldo se genera `madypack-….db.age` en `/var/lib/madypack-cifrados` (modo 640, también 14, misma poda), cifrada con la clave pública de `/etc/madypack/respaldo-age.pub`. El respaldo sin cifrar sigue en 600 y es el que se usa para restaurar rápido en este servidor. Si el cifrado falla, el respaldo sin cifrar igual se hace, no se poda nada y la unidad queda en error.
- **Cuánto se pierde.** Hasta 24 horas de cotizaciones. El correo interno de cada cotización (asunto "Cotización web · …")
  queda además en la casilla de destino, si el envío funcionó.
- **Modo `--solo-cifrado` (decisión del dueño D9, 06/12/2026; opt-in, la unidad actual no lo usa).** Con `--cifrar-para ARCHIVO --solo-cifrado` el respaldo local queda **solo cifrado**: se respalda y se verifica (`integrity_check`) en una carpeta temporal privada, se cifra a `madypack-….db.age` (más su `.sha256`) en `--destino` (y también en `--destino-cifrado`, si se pasa) y lo que estaba en claro se borra: en `--destino` no queda ningún `.db`. `--conservar N` poda las `.age`. El programa imprime el SHA-256 del respaldo **en claro** para comprobar una restauración (`age -d -i CLAVE_PRIVADA madypack-….db.age | sha256sum` tiene que dar el mismo). Si el cifrado falla sale con 1 y no deja ningún respaldo en claro. Los `.db` en claro que ya hubiera en `--destino` no se tocan: retirarlos es un paso aparte del plan de DevOps, con OK del dueño. Para activarlo, cambiar el `ExecStart` de la unidad a `--destino /var/lib/madypack/respaldos --conservar 14 --cifrar-para /etc/madypack/respaldo-age.pub --solo-cifrado` (más `--destino-cifrado /var/lib/madypack-cifrados` si se sigue sacando la copia). `estado_respaldo` (el parte de estado) y `parte-diario` no dependen del `.db` en claro: el primero escribe solo la hora en `ultimo-respaldo.json` y el segundo solo lee ese archivo. **Restaurar** parte del `.age`: `verificar_respaldo RESPALDO.db.age --identidad CLAVE_PRIVADA` (descifra y restaura en una carpeta temporal; ver `docs/guias/verificacion-restauracion.md`).
- **Los respaldos tienen datos personales.** Quedan 600, en una carpeta 700 del usuario `madypack`; 14 días es más corto que
  cualquier plazo de retención que se elija en el Issue #11. Si cambia ese plazo, el de los respaldos nunca debe superarlo.
  Si alguien pide la baja de sus datos, desaparecen de los respaldos a más tardar a los 14 días.

**Instalar (DevOps, con OK del dueño).** Las unidades salen del release actual, que ya trae `deploy/`. Antes de la corrida de prueba, una sola vez, los requisitos de la copia cifrada (el dueño entrega la clave **pública** `age1…`; la privada no se pide ni se guarda en el servidor):
```bash
command -v age                                         # age instalado (binario de FiloSottile/age; verificar su sha256)
printf '%s\n' 'age1…' > /etc/madypack/respaldo-age.pub; chmod 644 /etc/madypack/respaldo-age.pub   # clave pública del dueño
install -d -o madypack -g respaldo-lector -m 2750 /var/lib/madypack-cifrados                      # grupo del usuario lector (ver abajo)
```
Después las unidades:
```bash
install -m 644 /opt/apache/madypack/current/deploy/madypack-respaldo.service /etc/systemd/system/
install -m 644 /opt/apache/madypack/current/deploy/madypack-respaldo.timer   /etc/systemd/system/
systemctl daemon-reload
systemctl start madypack-respaldo.service            # corrida de prueba: tiene que terminar bien
systemctl status madypack-respaldo.service --no-pager
ls -l /var/lib/madypack/respaldos                    # un archivo madypack-*.db, permisos -rw-------, dueño madypack
ls -l /var/lib/madypack-cifrados                     # un archivo madypack-*.db.age, permisos -rw-r-----, grupo respaldo-lector
systemctl enable --now madypack-respaldo.timer
systemctl list-timers madypack-respaldo.timer        # muestra la próxima corrida
```
Si la corrida de prueba falla, no se activa el timer. Para sacarlo: `systemctl disable --now madypack-respaldo.timer` (los
respaldos ya hechos quedan). Un respaldo que falla no avisa a nadie todavía: se ve con
`systemctl status madypack-respaldo.service` o `journalctl -u madypack-respaldo.service`. 
**Copia fuera del servidor (decisión del dueño, 05/11/2026; falta aplicar).** El servidor de Datamaq (`vps-datamaq`, mismo proveedor que este) **descarga** cada día las copias cifradas; producción no sube nada a ningún lado.
- **Se cifra acá, no allá.** La llave de descarga solo ve archivos `.age`: si alguien compromete `vps-datamaq`, no se lleva datos legibles. Con descarga en claro sí se los llevaría.
- **La clave privada de age** está solo en la PC del dueño (y en su gestor de contraseñas). Si se pierde, las copias cifradas son ilegibles; los respaldos sin cifrar de este servidor siguen sirviendo.
- **Acceso de descarga (DevOps propone el mecanismo exacto y el dueño lo aprueba: toca accesos).** Usuario dedicado `respaldo-lector`, sin acceso a `/var/lib/madypack/`, con una llave SSH restringida que solo puede leer `/var/lib/madypack-cifrados`. Ejemplo de línea de `authorized_keys` (la ruta de `rrsync` cambia según la versión de rsync):
  `restrict,from="<IP de vps-datamaq>",command="rrsync -ro /var/lib/madypack-cifrados" ssh-ed25519 AAAA… bkp-madypack@vps-datamaq`.
  La llave privada nace en `vps-datamaq` y no sale de ahí.
- **En `vps-datamaq`:** un timer diario (04:30, después del respaldo de las 03:30) que trae los `.age`, con permisos 600, y deja 14. La retención de 12 meses (Issue #11) no se alarga: nada se guarda más de 14 días.
- **Qué cubre y qué no.** Cubre falla de disco o compromiso de uno de los dos servidores, y borrados por error. No cubre un problema de la cuenta o del proveedor, porque ambos servidores son del mismo proveedor.

El aviso por Telegram vive ahora en el repo mady-hub.

**Restaurar (DevOps, con OK del dueño; mientras el servicio está parado el sitio no puede guardar cotizaciones).** Probado el 05/11/2026 con una
base de prueba (5 cotizaciones, base dañada a propósito): quedó `ok 5` después de restaurar. No se probó todavía en el servidor.
Sin el cliente `sqlite3`: se usa el Python del venv, que siempre está.
```bash
# 1. Elegir el respaldo (el nombre más alto es el más reciente) y verificarlo: debe imprimir "ok" y la cantidad de cotizaciones.
ls -l /var/lib/madypack/respaldos
R=/var/lib/madypack/respaldos/madypack-AAAAMMDD-HHMMSS.db
/opt/apache/madypack/venv/bin/python -c "import sqlite3,sys; c=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True); print(c.execute('PRAGMA integrity_check').fetchone()[0], c.execute('SELECT COUNT(*) FROM cotizaciones').fetchone()[0])" "$R"
# 2. Parar el servicio y apartar la base actual (no se borra) con sus archivos -wal y -shm.
systemctl stop madypack.service
B=/var/lib/madypack/madypack.db; T=$(date +%Y%m%d-%H%M%S)
for s in "" -wal -shm; do [ -e "$B$s" ] && mv "$B$s" "$B.roto-$T$s"; done
# 3. Poner el respaldo como base, del usuario madypack y 600.
install -o madypack -g madypack -m 600 "$R" "$B"
# 4. Arrancar y comprobar: /api/health 200, y la misma cantidad de cotizaciones que en el paso 1.
systemctl start madypack.service
curl -s http://127.0.0.1:8001/api/health
```
Después hay que revisar si quedaron mails pendientes: el comando `infrastructure.operacion.reenviar_pendientes` sin `--confirmar`
solo simula y cuenta; necesita el mismo entorno que el servicio (`/etc/madypack/produccion.env`, root:root 0600). Con ese archivo en 0600 se corre con `systemd-run --quiet --pipe --wait --collect -p User=madypack -p Group=madypack -p EnvironmentFile=/etc/madypack/produccion.env /opt/apache/madypack/venv/bin/python -m …` (igual que la prueba en seco del export; confirmado por DevOps). No cargar el archivo con `. archivo` en un shell: lo ejecuta como código. La base apartada (`madypack.db.roto-…`) tiene datos personales: se borra cuando el dueño lo decida, no antes.

**Si se perdieron la base y los respaldos de este servidor y solo queda la copia cifrada** (la de `vps-datamaq`): en la PC del dueño se descifra con la clave privada, se verifica con el mismo comando del paso 1 y se copia al servidor como `$R`; después se sigue desde el paso 2. Descifrado probado en local (cifra, descifra y la base queda íntegra); no se probó en el servidor.
```bash
age -d -i ~/.config/madypack/respaldo-age.txt -o madypack-AAAAMMDD-HHMMSS.db madypack-AAAAMMDD-HHMMSS.db.age
```

## Datos reales del servidor (confirmados por DevOps, solo lectura)

### Staging

| Concepto | Valor |
|---|---|
| Servicio | `staging-madypack.service` (activo el 05/11/2026) |
| Usuario del servicio | `madypack-staging` (sin shell) |
| Puerto del backend | `8002` (loopback) |
| Workers | `2` |
| Carpeta de releases | `/opt/apache/staging-madypack` (`releases/<commit>`; `current` apunta al último desplegado por el CI) |
| Base SQLite | `/var/lib/madypack-staging/madypack.db` (StateDirectory) |
| Archivo de entorno del servicio | `/etc/madypack-staging/staging.env` (root:root 0600: systemd lee el `EnvironmentFile` como root antes de arrancar el servicio; el usuario de la aplicación no necesita leerlo) |
| Cuenta de despliegue | `deploy-madypack-staging`, sin shell, home `/var/lib/deploy-madypack-staging` |
| Incoming | `/var/lib/deploy-madypack-staging/incoming` |
| Wrapper SSH (forced command) | `/usr/local/sbin/deploy-madypack-staging-ssh-wrapper` (copia de `deploy/wrapper-ssh.sh`) |
| Instalador | `/usr/local/sbin/madypack-staging-install` (copia de `deploy/instalar.sh`, root:root 0755) |
| Configuración del instalador | `/etc/madypack-staging/instalar.env` (root:root 0644, basado en `instalar.env.ejemplo`) |
| Vhost | `/opt/apache/conf/vhosts/staging.madypack.com.ar.conf`. Plantilla sincronizada: `deploy/vhost-staging.conf.ejemplo` (sección "Vhost de staging") |
| Apache | corre como `apache:webusers`; sirve detrás de Cloudflare con remoteip; `CONFIAR_PROXY=true` |
| Python | 3.12 instalado por DevOps; el venv vive en `/opt/apache/staging-madypack/venv` |
| Disco | 7,0 GB libres de 38 GB (82 % usado, 05/11/2026): `MADY_CONSERVAR=3` |
| Recarga de Apache | `systemctl reload httpd`, tras `/opt/apache/bin/httpd -t` (solo si cambia el vhost) |

### Producción (05/11/2026)

| Concepto | Valor |
|---|---|
| Servicio | `madypack.service`, `enabled` y activo; 2 workers de uvicorn en `127.0.0.1:8001` |
| Usuario del servicio | `madypack` |
| Carpeta de releases | `/opt/apache/madypack` (`releases/<commit>`, `current` atómico, venv en `/opt/apache/madypack/venv`) |
| Archivo de entorno | `/etc/madypack/produccion.env` (root:root 0600: systemd lee el `EnvironmentFile` como root antes de arrancar el servicio; el usuario de la aplicación no necesita leerlo; `ENTORNO=prod`, correo habilitado, SMTP por `<host-del-servidor>:587` con STARTTLS) |
| Redirecciones de WordPress | `/opt/apache/conf/redirecciones-madypack.conf` (copia de `deploy/redirecciones-apache.conf.ejemplo`, incluida con `Include` desde el vhost) |
| Vhost | `/opt/apache/conf/vhosts/madypack.com.ar.conf`, **administrado por el panel de hosting**: no tocar ese dominio desde el panel (puede sobrescribirlo). Plantilla: `deploy/vhost-produccion.conf.ejemplo` |
| Vhost de ensayo | `prueba-corte.madypack.com.ar` (solo localhost, hacia el 8001) |
| Handler PHP global | `/opt/apache/conf.d/05-handler.conf` manda todo `.php` a un FastCGI inactivo: por eso la regla de redirecciones da 410 a los `.php` (sin ella, 503) |
| Correo | el servidor de correo (Exim) pide `AUTH LOGIN` tras STARTTLS en el 587; la casilla `cotizacion@madypack.com.ar` es un buzón real, no un alias |

## Flujo completo

1. Push a `develop`. `ci.yml` corre `./scripts/ci.sh` con Python 3.12 (ruff, mypy, shellcheck, pytest).
2. Si el CI pasa, el job `paquete` arma `madypack-backend-<commit>.tar.gz` con `git archive` del commit
   exacto, agrega `VERSION` y calcula `.sha256`. Los sube como artefacto.
3. **Transporte (un solo stream):** el job hace `tar -cf - <paquete>.tar.gz <paquete>.tar.gz.sha256`
   por stdin y ejecuta por SSH `<commit>` como cuenta `deploy-madypack-staging`. No hay scp ni sftp.
4. **Wrapper** (`deploy/wrapper-ssh.sh`, forced command):
   - limpia el entorno (`env -i`, PATH fijo, sin `BASH_ENV` ni `LD_PRELOAD`) y usa rutas absolutas;
   - valida que `SSH_ORIGINAL_COMMAND` sea exactamente 40 hexadecimales;
   - lee el stream con límite de 100 MB y de 120 s;
   - exige un tar con **exactamente dos archivos regulares**, con los nombres esperados; rechaza enlaces,
     rutas con `..` o absolutas, y tars truncados;
   - extrae solo esos dos archivos a `incoming/`, sin seguir enlaces;
   - llama al instalador por `sudo -n` con el commit validado. Si el instalador falla, borra lo que dejó en incoming.
5. **Instalador** (`deploy/instalar.sh`, root). Vuelve a validar todo; no confía en el wrapper:
   - PATH fijo al inicio; lee `/etc/madypack-staging/instalar.env` solo si es archivo regular, de root:root y sin escritura para grupo ni otros;
   - toma un lock (`flock`); verifica el SHA256 del paquete contra su `.sha256` y el nombre;
   - rechaza rutas inseguras, enlaces y `VERSION` que no coincide;
   - extrae en `releases/<commit>/`, lo deja **de root y sin escritura para grupo ni otros** (la cuenta del
     servicio puede leer, no modificar);
   - crea o actualiza `venv/` con `pip --only-binary=:all: --require-hashes` (solo si cambian los requisitos);
   - cambia `current` con `ln` + `mv -T` (atómico); Apache sigue el enlace sin recargar;
   - reinicia **solo** `staging-madypack.service` (root, sin sudo adicional);
   - espera a que `http://127.0.0.1:8002/api/health` responda con el commit nuevo;
   - si falla, vuelve `current` al release anterior, reinicia y verifica; si también falla, sale con error;
   - si todo va bien, borra el paquete de incoming y conserva `MADY_CONSERVAR=3` releases (nunca el actual).

## Configuración que debe quedar en el servidor

**Cuenta de despliegue:**

- Login shell: **`/bin/sh` (o `/bin/bash`), no `/usr/sbin/nologin` ni `/bin/false`.** `sshd` ejecuta el
  `command=` a través de la shell de la cuenta (`$SHELL -c "..."`). Con `nologin` o `false` el forced command
  nunca corre. La cuenta no tiene acceso interactivo porque `command=` y `no-pty` lo impiden.
- Home `/var/lib/deploy-madypack-staging`. **`~/.ssh` y `authorized_keys` propiedad de root**, no escribibles
  por la cuenta. Así la cuenta no puede agregarse claves ni cambiar la línea `command=`.

**sshd** (`/etc/ssh/sshd_config`):

```
Match User deploy-madypack-staging
    PasswordAuthentication no
    KbdInteractiveAuthentication no
    AuthenticationMethods publickey
    AllowAgentForwarding no
    AllowTcpForwarding no
    PermitTunnel no
    GatewayPorts no
    X11Forwarding no
    PermitTTY no
    PermitUserRC no
```

Si el OpenSSH del servidor no acepta `KbdInteractiveAuthentication`, usar `ChallengeResponseAuthentication no`.
`PermitUserEnvironment` es una directiva global: va fuera de `Match` (`sshd -t` la rechaza dentro). No se
pone en el bloque.

**La protección contra variables inyectadas depende de dos cosas.** Primero, que `~/.ssh` y `authorized_keys`
sean de root y no escribibles por la cuenta: así no puede crear `~/.ssh/environment` ni agregar opciones
`environment=`. Segundo, que el `command=` arranque con `env -i`, que descarta lo que llegue del entorno.
Si cualquiera de las dos cambia, la mitigación deja de valer.

**authorized_keys** (root, ver `authorized_keys.ejemplo`): la línea con `command=` que ejecuta
`/usr/bin/env -i PATH=... SSH_ORIGINAL_COMMAND="$SSH_ORIGINAL_COMMAND" MADY_INCOMING=... MADY_INSTALADOR=...
/usr/local/sbin/deploy-madypack-staging-ssh-wrapper`, y las opciones
`no-pty,no-port-forwarding,no-agent-forwarding,no-X11-forwarding`.

**Por qué `SSH_ORIGINAL_COMMAND` va de nuevo en el `command=` (defecto corregido).** sshd pone el commit que manda
el cliente en `SSH_ORIGINAL_COMMAND` y ejecuta `<shell de la cuenta> -c "<command>"`. El `command=` arranca con
`/usr/bin/env -i`, que BORRA ese entorno. Sin el reenvío el wrapper no recibía el commit y salía con uso (exit 2).
Cómo se corrige: la línea pasa la variable como argumento, `SSH_ORIGINAL_COMMAND=\"$SSH_ORIGINAL_COMMAND\"`
(en el archivo, las comillas `\"` son escapes de authorized_keys, y sshd las convierte en `"`). La shell expande la
variable entre comillas dobles, y el resultado de una expansión no se vuelve a interpretar: un valor hostil
(`; id`, `$(id)`, comillas, vacío o de 41 caracteres) llega como texto y no ejecuta nada. El wrapper sigue
exigiendo exactamente 40 hexadecimales. La prueba `backend/tests/deploy/test_authorized_keys.py` extrae la línea
real y la ejecuta con `/bin/sh -c` y la variable en el entorno, como sshd. No simula el ssh a mano.

**Diferencias entre la prueba y el flujo real (lo que se sabe y lo que no):**

- *Shell de la cuenta:* sshd ejecuta `<shell de la cuenta> -c "<command>"`. En el servidor, la cuenta tiene `/bin/sh`.
  La prueba usa `/bin/sh` de la PC (dash en Debian/Ubuntu). En distribuciones donde `/bin/sh` es bash, la expansión
  entre comillas dobles es la misma. No se probó con sshd real.
- *Variables:* sshd deja en el entorno, además de `SSH_ORIGINAL_COMMAND`, variables como `HOME`, `USER`, `SHELL`, `PATH`
  y `LOGNAME`. `env -i` las borra todas: el wrapper solo ve lo que la línea le pasa. La prueba pone solo `PATH`,
  `HOME`, `USER` y `SSH_ORIGINAL_COMMAND`.
- *Stream:* el tar llega por stdin al comando. sshd no lo toca. Aquí también.
- *Escapes:* las reglas de escape de la prueba (`\"` y `\\`) son las de authorized_keys tal como las documenta
  OpenSSH. No se comprobó con el `sshd` del servidor.
- *sudo:* la línea no fija `MADY_USAR_SUDO`, así que en el servidor el wrapper usa el default `1` y llama
  `/usr/bin/sudo -n`. La prueba pone `MADY_USAR_SUDO=0`, porque no hay sudo ni sudoers en la PC. El camino con sudo
  no está probado aquí: lo cubren el `visudo -cf` y la prueba en el servidor.
- *Config del instalador:* con sudo, el entorno se reinicia (`env_reset`) y el instalador lee su configuración de
  `/etc/madypack-staging/instalar.env`. En la prueba, esa configuración la fija el doble del instalador.

**sudoers** (ver `sudoers.ejemplo`): `/etc/sudoers.d/deploy-madypack-staging`, modo 0440, root:root.
Validar antes de instalar con `visudo -cf <archivo>`. Solo permite el instalador, sin contraseña, con
`env_reset`. Visto que el instalador corre como root, `MADY_USAR_SUDO=0` en su configuración.

**Archivos de configuración** (root:root):

- `/etc/madypack-staging/instalar.env` (0644), a partir de `instalar.env.ejemplo`.
- `/etc/madypack-staging/staging.env` (root:root 0600), a partir de `staging.env.ejemplo`.
  Ahí van `SECRETO_IP` y `SMTP_CONTRASENA`. Nunca en el repo ni en el chat. Con 0600, systemd lo lee como root antes
  de arrancar el servicio y el usuario `madypack-staging` no necesita leerlo (ni debe poder: así un fallo de la app no
  expone los secretos). Lo mismo rige para `/etc/madypack/produccion.env`.

**Dependencias del servidor:** `python3.12`, `curl`, `flock` (util-linux), `sha256sum`, `tar`, `sudo`, `timeout`
(coreutils), `systemctl`.

**Apache:** ver la sección "Vhost de staging" más arriba.

**IP real del visitante (`CONFIAR_PROXY` y `PROXIES_CONFIABLES`):** la app ve a Apache como la conexión
directa (`127.0.0.1`). Con `remoteip`, Apache ya tiene la IP real del visitante, y `mod_proxy` la agrega como
último valor de `X-Forwarded-For`. La app recorre esa cadena de derecha a izquierda, saltando los proxies de
confianza, y se queda con el primer valor que no lo es. Así, un `X-Forwarded-For` que mande el visitante no
cambia nada: el valor de la izquierda lo escribe el cliente. Solo se lee la cadena si la conexión directa
viene de `PROXIES_CONFIABLES`. Si el encabezado tiene algo que no es una IP, se ignora entero.
Si Apache estuviera en otra máquina, poner su IP en `PROXIES_CONFIABLES`.

**`mod_remoteip` y Cloudflare (ejemplo y qué verificar).** El ejemplo está en
`deploy/remoteip-cloudflare.conf.ejemplo`: `RemoteIPHeader CF-Connecting-IP` y los rangos de Cloudflare como
`RemoteIPTrustedProxy`, copiados de https://www.cloudflare.com/ips-v4 y https://www.cloudflare.com/ips-v6 (volver a
copiarlos al aplicarlo). Está **sin aplicar y sin verificar en el servidor**. Los rangos de Cloudflare no van en
`PROXIES_CONFIABLES`: el backend habla con Apache, no con Cloudflare. Verificación (DevOps, con OK del dueño): con
dos conexiones desde IP distintas, el log de Apache debe mostrar las dos IP reales en `%h`, y el contador por
hora del backend debe contarlas por separado; con `CF-Connecting-IP` falsificada desde una conexión que no sea de
Cloudflare, Apache debe ignorarla. Si falta remoteip, todos los visitantes de un mismo borde comparten el cupo de
envíos por hora. Conviene además que el origen solo acepte tráfico de Cloudflare (firewall o Authenticated Origin Pulls).

**Uvicorn tiene su propia lista de confianza.** Aparte de `PROXIES_CONFIABLES`, uvicorn 0.54 (versión fijada en
`backend/requirements.txt`) trae `--proxy-headers` activado y confía, por defecto, en `127.0.0.1,::1`
(`--forwarded-allow-ips` o la variable `FORWARDED_ALLOW_IPS`). Cuando la conexión viene de esas IP, uvicorn reemplaza
`request.client` por el último valor no confiable de `X-Forwarded-For` y toma `X-Forwarded-Proto`. Son dos listas
independientes (la de uvicorn y la de `PROXIES_CONFIABLES`): hoy dan el mismo resultado porque las dos son
loopback, pero si Apache pasara a otra máquina hay que cambiar las dos (`PROXIES_CONFIABLES` y
`--forwarded-allow-ips`/`FORWARDED_ALLOW_IPS` en `deploy/staging-madypack.service`). El servicio de ejemplo no fija
`--forwarded-allow-ips` y deja el default; dejarlo explícito sería un cambio de la unidad en el servidor.

**Ruta `/enviar.php` (Issue #2): retirada.** El formulario de la página envía a `/api/cotizaciones`, y el alias
`/enviar.php` se quitó del backend y de las plantillas de vhost (el PHP es legado y no vive en `main` ni en `develop`).
Los vhosts ya instalados en el servidor pueden conservar el `ProxyPass` y el `LocationMatch` de `/enviar.php`: son
inocuos (el backend responde 404) y se quitan la próxima vez que DevOps toque el vhost.

**Copia de los scripts:** `instalar.sh` y `wrapper-ssh.sh` se copian a `/usr/local/sbin/` (root:root 0755).
Si cambian en el repo hay que volver a copiarlos. DevOps puede verificar el SHA256 contra el commit.

## Dependencias de Python

`backend/requirements.txt` tiene **hashes** (pip-tools). Se instala con
`pip install --only-binary=:all: --require-hashes`: solo wheels, y cada archivo tiene que coincidir con
su SHA256. Así no se ejecuta código de un `setup.py` ni entra una dependencia alterada.

Regenerar el lock (desde la raíz, con red):

```bash
./scripts/regenerar-requisitos.sh
```

## Por qué dos workers son seguros

El límite de 5 envíos por hora y la idempotencia viven en **SQLite**, no en memoria:

- El conteo de intentos se hace en una transacción `BEGIN IMMEDIATE`: registrar y contar son una sola
  operación. Dos workers no pueden leer el mismo conteo.
- La idempotencia usa `INSERT ... ON CONFLICT`: atómica.
- `SECRETO_IP` viene del mismo archivo de entorno para ambos workers, así que la huella de IP es la misma.

La prueba `test_conteo_es_atomico_entre_conexiones_concurrentes` usa 12 hilos con conexiones separadas.
**Todavía no se probó con dos procesos reales de uvicorn bajo carga.**

## Cómo se prueba (lo que sí está probado)

```bash
./scripts/ci.sh      # ruff, mypy, shellcheck y 146 pruebas
```

- `backend/tests/deploy/test_instalar.py` (32): `instalar.sh` real en una carpeta temporal, con un systemctl
  doble y un /api/health doble. Release nuevo, poda, **rollback**, SHA256 inválido, rutas `../`, enlaces,
  argumentos maliciosos, configuración de otro dueño o escribible, layout de permisos del release, PATH hostil.
- `backend/tests/deploy/test_wrapper.py` (21): `wrapper-ssh.sh` con el stream por stdin. Tar con un archivo
  extra, sin sha, nombres distintos, enlace, ruta `../`, truncado, exceso de tamaño, stream que no termina
  (timeout), pedidos inválidos, y **entorno hostil** (`LD_PRELOAD`, `BASH_ENV`, `PATH` con trampas).
- `backend/tests/deploy/test_config_staging.py` (3): `staging.env.ejemplo` tiene todas las variables de
  `Ajustes` y los valores decididos; la unidad arranca uvicorn en loopback con 2 workers.
- `systemd-analyze verify` sobre la unidad: solo falla porque el venv no existe aquí.
- shellcheck sobre `instalar.sh`, `wrapper-ssh.sh`, `run.sh`, `scripts/`.

## Verificado en el servidor (22/10/2026, corrida 39823089152)

Primer despliegue automático real, intento 3: release `5daf9b4` activo en staging, `/api/health` responde con ese
commit, servicio con 2 workers en 127.0.0.1:8002. Eso prueba en un servidor real:

- `sshd` con `command=` y la llave real de la cuenta de despliegue (con la línea corregida de `SSH_ORIGINAL_COMMAND`).
- El shell `/bin/sh` de la cuenta, con `sshd` ejecutando `/bin/sh -c "<command>"`.
- `sudo` con el sudoers acotado al instalador: solo se aceptan 40 hexadecimales, y el instalador corre bajo `env_reset`.
- El instalador completo bajo sudo: release, cambio de `current`, reinicio y chequeo.
- systemd con `ProtectSystem=full` y `StateDirectory`: el servicio arranca y responde.
- El ProxyPass de `/api/` por Apache hacia 127.0.0.1:8002.

## Verificado en staging hoy (22/10/2026), sin credencial

El Basic Auth del vhost está **retirado temporalmente** a pedido del dueño. Por eso estas pruebas salen sin
credencial. Resultados:

- `POST /enviar.php` y `POST /api/cotizaciones` responden `{"ok":true}` y guardan la cotización (el alias
  `/enviar.php` existía entonces y se retiró después).
- `GET /api/cotizaciones` responde `303` a `/index.html#cotizar`.
- Cantidad menor a 1000: `422`, y no se guarda nada.
- Honeypot (campo `web` completo): `200` silencioso, y no se guarda nada.
- La IP queda guardada como hash de 64 caracteres, no en claro.
- Las cabeceras de seguridad llegan en las respuestas: las pone el vhost (ver la decisión de cabeceras en el
  código: el backend ya no las repite).

**Cómo se restaura el Basic Auth:** DevOps tiene un respaldo del vhost en el servidor. Restaurarlo y recargar Apache
(`/opt/apache/bin/httpd -t` y después `systemctl reload httpd`). La ruta exacta del respaldo la confirma DevOps; no
está escrita aquí. Hasta que se restaure, cualquiera puede llegar a `/api/`.

## Qué NO está verificado

- ~~**Correo SMTP real.**~~ Verificado el 05/11/2026 en producción: `probar-correo` envió un mail real (código 0) y una
  cotización de prueba por `POST /api/cotizaciones` en `prueba-corte` devolvió `{"ok":true}`. Con `MAIL_HABILITADO=false`
  las cotizaciones quedan pendientes.
- **Basic Auth con credencial** en `/api/`: retirado hoy (ver arriba). Hay que probarlo con
  credencial válida y con una inválida antes de dar el sitio por terminado.
- **Rollback en el servidor real** (`instalar.sh --revertir`). Está probado con dobles de `systemctl` y `/api/health`,
  no en el servidor.
- **`run.ps1`**: sin PowerShell en la PC de desarrollo. Todos sus subcomandos son de revisión manual.
- **`visudo -cf`** sobre el sudoers: se usó el archivo en el servidor; no se corrió `visudo` aquí.
- **MIME, compresión y caché del vhost** en las respuestas reales, y `httpd -t` sobre la plantilla. La plantilla no se
  comprobó con `httpd -t` en esta PC.
- **Dos workers bajo carga real.** La prueba E2E tiene dos procesos, pero sin tráfico real. No se midió concurrencia.
- ~~**Correo a MadyPack y confirmación al cliente**, con destinatarios reales.~~ Verificado el 05/11/2026 con un pedido real
  desde `madypack.com.ar`: llegó el mail interno a `contacto@madypack.com.ar` con todos los datos, incluido "Comentarios", y
  la confirmación al solicitante, que **no** incluye "Comentarios" a propósito. Sigue sin comprobarse que la respuesta del
  cliente a la confirmación llegue a `contacto@` (`MAIL_RESPUESTAS`).

## Preguntas abiertas

1. ~~**Producción (`main`):** no tiene diseño de despliegue a propósito.~~ Resuelta el 05/11/2026: se despliega a mano con
   `scripts/desplegar-produccion.sh` (ver "Despliegue a producción").
2. **Login shell de la cuenta `deploy-madypack-staging`:** hay que cambiarlo a `/bin/sh` o `/bin/bash` para
   que el forced command corra. ¿DevOps lo acepta? Es la única excepción a "sin shell".
3. **`visudo -cf`** sobre el sudoers antes de instalarlo (DevOps).
4. **Python 3.12** con dnf: cuándo queda instalado (bloquea el primer despliegue).

## Respondidas por el informe de DevOps

| Pregunta anterior | Respuesta |
|---|---|
| ¿Cómo llega el paquete a incoming? | Stream por stdin al wrapper forzado (sin scp ni sftp). |
| Rutas, puerto y nombre del servicio | `/opt/apache/staging-madypack`, puerto 8002, `staging-madypack.service`. |
| ¿Quién es dueño de `current/` y `venv/`? | root. La cuenta de despliegue no es dueña de nada del release. |
| ¿`CONFIAR_PROXY` y Basic Auth? | Mismo vhost. `CONFIAR_PROXY=true`. Apache detrás de Cloudflare con remoteip. |
| ¿Staging lleva `noindex`? | Sí. Lo pone el vhost (`X-Robots-Tag`). |
| Retención de incoming y de releases | `MADY_CONSERVAR=3`. El wrapper borra incoming si falla; el instalador lo borra si todo va bien. |

## Export diario de cotizaciones (vps-mady)

Un archivo JSON por día con el conteo agregado de cotizaciones (fecha, total y cantidad por estado del mail), sin datos personales. Lo escribe `madypack-export-cotizaciones.timer` **todos los días a las 06:00, hora de Argentina**, y el archivo que queda es el del **día anterior**. El contrato para quien lo consume (mady-hub) está en `docs/referencia/export-cotizaciones.md`.

- **Carpeta de salida:** `/var/lib/madypack-exportes` (`EXPORT_COTIZACIONES_RUTA`). La crea DevOps antes de instalar el timer, con dueño `madypack`, grupo `madypack-exportes` y modo `2750` (setgid: los archivos heredan el grupo). Fuera de los releases.
- **Archivo:** `AAAA-MM-DD.json`, modo `0640`, dueño `madypack`, grupo `madypack-exportes`. El lector es la cuenta `mady-hub`, que es miembro de `madypack-exportes`.
- **Grupo y mecanismo:** la unidad pone `EXPORT_COTIZACIONES_GRUPO=madypack-exportes` y `SupplementaryGroups=madypack-exportes`. El proceso sigue siendo `madypack`; el grupo entra como suplementario, sin ser miembro permanente y sin root. Así `os.chown` puede asignarlo al archivo. Descartado: agregar `madypack` al grupo (le daría al proceso de la app acceso de grupo a todo lo de `madypack`, incluido `produccion.env`), y `StateDirectory` (crea la carpeta con el grupo `madypack` y systemd lo vuelve a poner en cada arranque).

**Decisiones técnicas (y alternativas evaluadas):**
- **`--ayer` en la CLI**, no un `$(date -d yesterday)` en la unidad: la unidad no usa shell. Calcula el día de negocio anterior al momento de correr (`dia_de_ayer`, en `domain`). Excluyente con `--fecha`.
- **`Persistent=true`**: si el servidor estuvo apagado a las 06:00, corre al arrancar. Es seguro porque `--ayer` calcula el día al momento de correr: el archivo sigue siendo el del día anterior correcto.
- **Zona explícita en `OnCalendar`** (`America/Argentina/Buenos_Aires`): DevOps verificó que systemd 239 la acepta.
- **Hora de las 06:00:** a las 00:00 (hora de Argentina) el día de negocio ya cerró, así que a las 06:00 está completo y deja dos horas de margen antes del reporte de las 08:05.
- **Misma cuenta y mismo entorno que `madypack-respaldo`** (`madypack`, `/etc/madypack/produccion.env`): es la única cuenta que puede leer la base (archivo 600 con `-wal` y `-shm`).
- Descartado: un cron o un timer en otra cuenta (no puede leer la base), o un export desde el frontend (no se publica nada del frontend).

**Instalar (DevOps de vps-mady, con OK del dueño).** Copiar los archivos de `deploy/` y verificar su sha256 contra el repo. **El orden importa:** el grupo, la cuenta lectora y la carpeta van ANTES de instalar el timer; con `SupplementaryGroups` un grupo inexistente hace fallar la unidad (status 216/GROUP).

```
# 1. Grupo, cuenta lectora y carpeta (antes que nada)
groupadd madypack-exportes
usermod -aG madypack-exportes mady-hub            # cuenta lectora del hub (la crea DevOps)
install -d -o madypack -g madypack-exportes -m 2750 /var/lib/madypack-exportes
# 2. Unidad y timer
install -m 644 deploy/madypack-export-cotizaciones.service deploy/madypack-export-cotizaciones.timer /etc/systemd/system/
systemctl daemon-reload
# Prueba en seco (abajo) ANTES de activar el timer.
systemctl enable --now madypack-export-cotizaciones.timer
systemctl list-timers 'madypack-export-cotizaciones*'
```

**Prueba en seco** (la hace DevOps, con privilegios, como la cuenta de la unidad; la cuenta tiene shell `/sbin/nologin`). No hace falta ninguna regla de sudoers: se ejecuta con `sudo -u` desde una cuenta con privilegios o como root. Escribe en una carpeta de prueba, no en la de producción:

```
install -d -o madypack -g madypack -m 750 /var/tmp/export-prueba
# El archivo es root:root 0600. systemd lo lee igual que la unidad (como root, sin ejecutarlo como shell ni
# imprimirlo) y corre el comando con la cuenta de la unidad, que no puede leerlo. Confirmado por DevOps.
systemd-run --quiet --pipe --wait --collect -p User=madypack -p Group=madypack \
  -p SupplementaryGroups=madypack-exportes -p EnvironmentFile=/etc/madypack/produccion.env \
  -p Environment=EXPORT_COTIZACIONES_RUTA=/var/tmp/export-prueba \
  -p Environment=PYTHONPATH=/opt/apache/madypack/current/backend/src \
  /opt/apache/madypack/venv/bin/python -m infrastructure.operacion.exportar_cotizaciones --ayer
ls -l /var/tmp/export-prueba && cat /var/tmp/export-prueba/*.json
rm -r /var/tmp/export-prueba
```

Si la salida muestra `export escrito en ...` y un JSON con `version`, `fecha`, `total` y `por_estado`, sin nombres ni correos, la prueba está bien.

**Rollback:** `systemctl disable --now madypack-export-cotizaciones.timer`; `rm /etc/systemd/system/madypack-export-cotizaciones.{service,timer}`; `systemctl daemon-reload`. Los archivos ya escritos en `/var/lib/madypack-exportes` no se tocan: son historial.

**Lista de verificación para DevOps:**

- [x] La cuenta `madypack` lee la base (ya confirmado en la lista del resumen: `madypack:madypack 600`, con `-wal` y `-shm`).
- [x] Zona horaria `America/Argentina/Buenos_Aires` aceptada por systemd 239 en `OnCalendar`.
- [ ] **Antes de instalar el timer:** crear el grupo `madypack-exportes`, la cuenta lectora `mady-hub` dentro del grupo, y la carpeta `/var/lib/madypack-exportes` (`madypack:madypack-exportes`, `2750`). Sin el grupo, la unidad no arranca.
- [ ] Prueba en seco como `madypack` (comandos de arriba), con salida sin datos personales. La prueba escribe en `/var/tmp`, sin grupo.
- [ ] Confirmar que `mady-hub` lee `/var/lib/madypack-exportes/AAAA-MM-DD.json` (y no lee nada más de la carpeta).
- [ ] Instalar la unidad y el timer, con OK del dueño, después del merge y del despliegue (el módulo con `--ayer` tiene que estar en el release de producción antes de que el timer corra).
- [ ] Verificar la primera ejecución a las 06:00 del día siguiente: `journalctl -u madypack-export-cotizaciones.service` y que aparezca `/var/lib/madypack-exportes/AAAA-MM-DD.json` del día anterior.
- [ ] Confirmar que `madypack.service` y `madypack-respaldo` no cambian por esto (la unidad solo lee la base y escribe en su carpeta).

### Estado del último respaldo (ultimo-respaldo.json)

Cuando el respaldo diario termina bien, `madypack-respaldo.service` escribe `/var/lib/madypack-exportes/ultimo-respaldo.json` con la hora UTC de la copia (`{"respaldo_utc": "AAAA-MM-DDTHH:MM:SSZ", "version": 1}`). Solo la hora: sin nombre de archivo, sin ruta y sin contenido. El contrato para mady-hub está en `docs/referencia/estado-respaldo.md`.

- **Cómo se engancha:** `ExecStartPost` de la unidad de respaldo. En una unidad `oneshot`, systemd lo ejecuta solo si `ExecStart` sale con 0. Así, si el respaldo o el cifrado fallan, el archivo queda viejo y el hub avisa. Se descartó escribirlo dentro de `respaldar_base`: habría que cuidar ese caso en dos lugares.
- **Cómo escribe:** la misma escritura del export (`escribir_atomico` y `resolver_grupo`, sin duplicar código): grupo `madypack-exportes`, modo `0640`, reemplazo atómico.
- **Por qué `SupplementaryGroups`:** igual que el export. El proceso sigue siendo `madypack`; el grupo entra como suplementario para que `chown` lo pueda asignar, sin root ni membresía permanente.
- **El grupo debe existir antes de recargar la unidad.** Si no existe, systemd no arranca la unidad (status 216/GROUP) y el respaldo diario falla. El grupo `madypack-exportes` (gid 982) ya existe en vps-mady desde el 08/11/2026, creado por DevOps junto con la cuenta `mady-hub` (uid 985).

**Instalar o recargar (DevOps, con OK del dueño, después del merge y del despliegue de producción):**

```
getent group madypack-exportes                      # tiene que existir; si no, no seguir
cp -p /etc/systemd/system/madypack-respaldo.service /root/madypack-respaldo.service.anterior   # copia para el rollback
install -m 644 deploy/madypack-respaldo.service /etc/systemd/system/madypack-respaldo.service
systemctl daemon-reload
# El timer no cambia. No correr el respaldo a mano sin OK del dueño: crea una copia nueva.
```

**Rollback:** `install -m 644 /root/madypack-respaldo.service.anterior /etc/systemd/system/madypack-respaldo.service`; `systemctl daemon-reload`. Si se quiere volver al estado sin archivo, borrar `/var/lib/madypack-exportes/ultimo-respaldo.json`. El grupo no hace falta quitarlo: no afecta a nada más.

**Ruta de actualización (si el respaldo diario ya está instalado cuando llegue este cambio).** Hoy el respaldo diario no está instalado en producción: el único respaldo es el hecho a mano el 06/11, sin cifrar. El dueño lo instala con la versión del release actual de develop, que todavía no trae este cambio. Este cambio llega con el próximo release de producción.

- **Hasta ese momento, `ultimo-respaldo.json` no existe.** Ausente no significa "respaldo al día": el lector lo trata como sin dato.
- **Si el respaldo diario ya está instalado cuando llegue este cambio:** reinstalar la unidad (para que traiga `SupplementaryGroups` y el paso que escribe `ultimo-respaldo.json`), `systemctl daemon-reload`, y una corrida de prueba. La corrida de prueba crea una copia nueva: va con OK del dueño.
- **El procedimiento "Respaldo diario" de arriba no cambia.** DevOps lo sigue tal cual, adaptando solo el grupo de `/var/lib/madypack-cifrados` si `respaldo-lector` no existe.

**Lista de verificación para DevOps (estado del respaldo):**

- [x] Grupo `madypack-exportes` (gid 982) y cuenta `mady-hub` (uid 985) creados. Confirmado 08/11/2026.
- [ ] Grupo `madypack-exportes` existe antes de recargar `madypack-respaldo.service` (comando `getent` de arriba).
- [ ] Recargar `madypack-respaldo.service` con la unidad nueva (`daemon-reload`), después del merge y del despliegue, con OK del dueño.
- [ ] Verificar después del próximo respaldo diario (03:30): `/var/lib/madypack-exportes/ultimo-respaldo.json` existe, con `respaldo_utc` reciente y permisos `-rw-r----- madypack madypack-exportes`.
- [ ] Confirmar que `mady-hub` lo lee (y no lee otros archivos de la carpeta).

### Copia en Cloudflare R2 (decisión del dueño, 05/12/2026; falta aplicar)
La copia **ya cifrada con age** se sube a un bucket de R2 (`madypack-respaldos`, bloqueo de 14 días y ciclo de vida de 15 días, configurados en el panel de Cloudflare, no en el código). Procedimiento completo y pasos del dueño: `docs/procedimiento-respaldo-r2.md` (repo `mady`).
- **Código:** `backend/src/infrastructure/operacion/subir_respaldo_r2.py`, solo biblioteca estándar (firma SigV4 con `hmac` y `hashlib`, `urllib`): **no agrega dependencias** al servidor ni a `requirements`.
- **Unidades (borrador):** `deploy/madypack-respaldo-r2.service` (oneshot, usuario `madypack`) y `deploy/madypack-respaldo-r2.timer` (04:00, después del respaldo de las 03:30).
- **Credenciales:** `/etc/madypack/r2.env` (600, root) con `R2_ENDPOINT`, `R2_BUCKET`, `R2_ACCESS_KEY_ID` y `R2_SECRET_ACCESS_KEY`; la unidad lo lee con `EnvironmentFile=-` (el guion lo hace opcional). **Sin ese archivo está apagado**: sale con 0 y no toca el respaldo local.
- **Qué sube y qué no:** solo los `madypack-*.db.age`. Nunca la base en claro ni el `.sha256`. Nunca borra ni sobrescribe: `HEAD` primero (si existe, no se toca; con otro tamaño es un error) y `PUT` con `If-None-Match: *`.
- **Estado para el parte:** escribe `ultimo-respaldo-r2.json` en la carpeta del export con `ultima_copia_utc`, `edad_horas` y `estado`: `ok`; `alerta` (a más de 36 h o sin copia en R2); `apagado` (falta la configuración de R2, sale con 0); `sin_origen` (la carpeta de copias no existe o no tiene ningún `.db.age`, sale con 1). No hay `OnFailure=`: la alerta es el parte diario.
- **Carpeta de origen:** `R2_ORIGEN`, por defecto `/var/lib/respaldo-externo/madypack` (madypack:respaldo-externo 2750, confirmada por DevOps).
- **Rollback:** `systemctl disable --now madypack-respaldo-r2.timer` y borrar `/etc/madypack/r2.env`; para cortar el acceso, revocar el token en el panel.

### Modo del CTA: `ES_WHATSAPP` debe valer lo mismo en `instalar.env` y en el backend (épica #474)
Nombre del dueño (12/12/2026): `ES_WHATSAPP`, `true` = WhatsApp directo (por defecto), `false` = Chatwoot (chat widget). Los nombres viejos (`MADY_CTA_ASISTIDO`, `MADY_CTA_FILTRO`, `IS_CTA_ASISTIDO`, `CTA_ASISTIDO`, `CTA_FILTRO`) no se traducen: si están, la instalación o el arranque fallan y nombran `ES_WHATSAPP`.
Son **dos variables en dos lugares** y las dos son booleanas (`true` o `false` en minúsculas; vacía o ausente = `false`):

| Variable | Dónde | Qué decide | Cómo se aplica |
|---|---|---|---|
| `ES_WHATSAPP` | `instalar.env` | qué HTML y JS se publican (bloques `mp-cta:*`, `formulario-config.js`) | **reinstalar** el release; si Cloudflare cachea el JS, purgar `formulario-config.js` |
| `ES_WHATSAPP` | entorno del backend (`produccion.env`) | la entrega del WhatsApp por correo (la ruta `POST /api/consultas` se retiró en #124) | **reiniciar** el servicio |

**Se activan juntas:** la ruta `POST /api/consultas` ya no existe, así que el chequeo automático no puede confirmar que backend y sitio coincidan. El orden de activación queda pendiente de decisión del dueño.

**Qué verifica el instalador** (nada de esto depende del backend): `ES_WHATSAPP` debe ser `true` o `false`; cualquier línea con `mp-cta` que no sea un marcador válido (en una línea propia, `<!-- mp-cta:original -->`, `<!-- mp-cta:filtro -->` o `<!-- /mp-cta -->`, o su forma `/* … */` dentro de un `<script>`) aborta con el archivo y la línea; al terminar no puede quedar `__CTA_FILTRO__` ni un marcador `mp-cta` sin resolver en lo que se publica. Si algo falla, no se activa ningún release.
**Chequeo automático de la coincidencia:** el instalador no lee el entorno del backend (es otro archivo, y puede tener secretos), así que no puede comparar. El chequeo lee desde afuera el modo que publica la página (`ctaFiltro` o `ctaAsistido` en `formulario-config.js`) e informa la coincidencia como no verificada. Ver `docs/referencia/cta-modo.md`.

## Reenvío de mails pendientes (borrador, sin instalar)

El formulario responde antes de que salga el mail (#179). Si el envío al aviso de MadyPack falla dos veces seguidas,
la cotización queda guardada con el mail en «pendiente» y el log registra un ERROR con su id. Para reenviarlos:
`infrastructure.operacion.reenviar_pendientes --confirmar`.

Las unidades `madypack-reenviar-pendientes.service` y `madypack-reenviar-pendientes.timer` (cada 15 min) están en
`deploy/` como **borrador**: DevOps las instala aparte, después de revisar el plan. Sin instalarlas, los pendientes se
reenvían a mano.

Si la salida dice «omitidos (en curso en otro proceso)», es la guarda normal: otro proceso (el respaldo o el export) ya tiene esa cotización reclamada. No es una alarma.

Al reiniciar (`systemctl restart`), el proceso espera hasta 20 s a los envíos en curso. Systemd espera 90 s antes de
matar el grupo. Lo que no alcanza a salir queda pendiente y lo toma el reenvío.
