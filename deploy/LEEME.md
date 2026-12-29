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
instalador del servidor (bloque manual por release, con OK del dueño). La CSP no pasa por el instalador: cada
versión trae su `csp-politica.txt` (#50). Si `MADY_CSP_CONF` está en `instalar.env`, se quita en el mismo cambio que el
vhost: con las dos activas habría dos fuentes para la cabecera. Ningún release cambia el instalador del servidor solo.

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
cd /opt/apache/staging-madypack/current
PYTHONPATH=. /opt/apache/staging-madypack/venv/bin/python -m src.infrastructure.cli.respaldar_base \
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

- Variable `STAGING_INSTALADOR_SHA256`: el `sha256sum` del instalador instalado en el servidor de staging. Tiene que coincidir con `deploy/instalar.sh` del commit. Sin la variable, o si no coincide, el job se corta antes del `ssh`. La transformación de HTML, indexación, configuración JS y cálculo CSP corre sin privilegios `root` desde `scripts/preparar-release.sh` dentro del paquete, evitando actualizar `deploy/instalar.sh` ante cambios de aplicación o frontend.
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
4. Job `desplegar`, en el environment `produccion`: verifica el instalador contra `PROD_INSTALADOR_SHA256`, comprueba la línea base del sitio con `scripts/verificar-sitio.sh --produccion --linea-base`, envía el paquete por stdin al wrapper con `StrictHostKeyChecking=yes`, borra la llave y, al final, verifica el sitio hasta 6 veces con 10 s de espera. Si la verificación falla, el job termina con «desplegado; decidir rollback (madypack-install --revertir)».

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


## Documentación complementaria de despliegue

- [Corte de vhost y respaldos (producción)](corte-y-respaldos.md)
- [Configuración del servidor y verificación](configuracion-y-verificacion.md)
- [Tareas programadas (export diario y reenvío de mails)](tareas-programadas.md)
