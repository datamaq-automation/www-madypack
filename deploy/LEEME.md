# Despliegue a staging: BORRADOR para DevOps

Estado: **borrador, no aplicado en ningún servidor.** Este repo no despliega nada solo. El job de
despliegue de `.github/workflows/ci.yml` está comentado y no se activa.

- `develop` → staging.madypack.com.ar (futuro). Diseñado, no activo.
- `main` → madypack.com.ar. Diseñado en "Despliegue a producción" (más abajo): **preparado, apagado y sin aplicar
  en ningún servidor.** Producción sigue siendo WordPress hasta el corte.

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

**2. Enviar por un solo stream (en la PC).** La llave y el `known_hosts` los pasa el dueño; el script no los crea
ni los guarda, y no imprime la llave. La llave debe ser de permisos 600.

```bash
scripts/desplegar-staging.sh salida-despliegue/madypack-backend-<commit>.tar.gz \
  --llave RUTA_DE_LA_LLAVE --known-hosts RUTA_DEL_KNOWN_HOSTS \
  --host HOST_DE_STAGING --puerto PUERTO_SSH
```

El script verifica el SHA256 antes de enviar. Muestra solo la salida del instalador y su código de salida
(0 = OK; 1 = el chequeo falló y se revirtió; 2 = argumentos o paquete inválidos, no se envió nada).

**3. Respaldar la base ANTES de desplegar (en el servidor, como `madypack-staging`).** Con el venv y el
`PYTHONPATH` del release actual, el mismo comando que `./run.sh respaldar-base`:

```bash
cd /opt/apache/staging-madypack/current/backend
PYTHONPATH=src /opt/apache/staging-madypack/venv/bin/python -m cotizaciones.infrastructure.respaldar_base \
  --destino /var/lib/madypack-staging/respaldos
```

**4. Verificar en el servidor.**

```bash
readlink /opt/apache/staging-madypack/current        # debe apuntar a releases/<commit>
systemctl status staging-madypack.service             # active (running)
```

Verificar la salud por HTTPS con el Basic Auth del sitio. La credencial se pasa por variable de entorno y no se
imprime: se lee sin eco y se usa de inmediato.

```bash
read -rs -p "Basic Auth (usuario:clave): " STAGING_BASIC_AUTH; echo
curl -fsS -u "$STAGING_BASIC_AUTH" https://staging.madypack.com.ar/api/salud | grep -o '"commit":"[0-9a-f]*"'
unset STAGING_BASIC_AUTH
```

El `commit` que devuelve debe ser el del paquete enviado. Además, con el mismo Basic Auth, un GET a `/enviar.php` debe responder desde el backend con `303`:

```bash
curl -s -o /dev/null -w '%{http_code}\n' -u "$STAGING_BASIC_AUTH" https://staging.madypack.com.ar/enviar.php
```

**Rollback (si algo sale mal).** Activa un release que ya está en `releases/` (el instalador conserva los últimos
`MADY_CONSERVAR`, tres por defecto). Lo ejecuta DevOps con sudo, porque el forced command no hace rollback.

```bash
sudo /usr/local/sbin/madypack-staging-install --revertir <COMMIT_ANTERIOR>
```

Sale con 0 si el release anterior quedó activo y responde con su commit en `/api/salud`; con 1 si no hay ese
release o el chequeo falló (revisar el servicio a mano). Requiere que la copia instalada en `/usr/local/sbin`
sea la versión con `--revertir` (copiar otra vez `deploy/instalar.sh` si hace falta).

## Vhost de staging

La plantilla `deploy/vhost-staging.conf.ejemplo` es la que se entrega a DevOps. Decisiones:

- **Puerto 80** solo redirige a HTTPS. **Producción (madypack.com.ar) no se toca.**
- **Puerto 443**: `DocumentRoot /opt/apache/staging-madypack/current/frontend` con `Options -Indexes` y
  `AllowOverride None`. El `.htaccess` del frontend **se ignora a propósito**: es de otro hosting. Sus reglas que
  sí hacen falta están en el vhost: tipos MIME, compresión, caché y cabeceras. El forzado de HTTPS lo hace el puerto 80,
  y `datos/` no está bajo DocumentRoot.
- **Basic Auth** (`AuthName "Staging Madypack"`, `AuthUserFile /opt/apache/conf/auth/staging-madypack.htpasswd`) en
  el `Directory` (estáticos) y en un `LocationMatch "^/(api/|enviar\.php$)"` (URL que van al backend: un `Directory` no
  rige para ProxyPass).
- **Proxy**: `ProxyRequests Off`, `ProxyPreserveHost On`, `ProxyPass`/`ProxyPassReverse` de `/api/` y `/enviar.php`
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
con el `command=`, el `sshd` con la configuración final, Apache con `remoteip` y el ProxyPass de `/enviar.php`,
y el arranque de systemd con `ProtectSystem=full`. Son los puntos que este primer despliegue tiene que validar.
Del vhost: que `httpd -t` acepte la plantilla con los módulos reales del servidor; que el `LocationMatch` pida el
Basic Auth también para `/api/` y `/enviar.php`; que los MIME, la compresión y la caché se vean en las respuestas
reales (cabeceras `Content-Type`, `Content-Encoding` y `Cache-Control` de un GET a un `.webp` y a `/`); que la
redirección del puerto 80 lleve a HTTPS; y que las cabeceras de seguridad aparezcan en las respuestas del backend.

## Activar el despliegue automático a staging

El job `desplegar-staging` de `.github/workflows/ci.yml` corre solo si se cumplen tres cosas. **Hoy están
cargadas** (las cargó la orquestadora el 22/10/2026; los valores no van al repo ni a este documento):

- Variable del repo `STAGING_DEPLOY_HABILITADO` = `true`. Sin ella el job queda `skipped`.
- Secretos del repo, cargados:
  - `STAGING_SSH_KEY`: llave privada ed25519 dedicada a la cuenta `deploy-madypack-staging`. La privada original se
    destruyó después de cargarla; la pública está en `authorized_keys` del servidor, con la línea de `command=`.
  - `STAGING_HOST`: el host de staging.
  - `STAGING_PORT`: el puerto SSH del servidor.
  - `STAGING_HOST_KEY`: la línea de `known_hosts` del host, verificada contra su huella real antes de cargarla.
    El job usa `StrictHostKeyChecking=yes`: nunca `=no`.
- En el servidor: el wrapper y el instalador instalados, la línea de `authorized_keys` que corresponde a esa
  llave, y `sudoers` validado.

Para volver a activarlo en otro entorno: cargar los mismos nombres de variable y secretos, con valores nuevos. Si
se rota la llave, cambiar `STAGING_SSH_KEY` y la línea de `authorized_keys` juntos.

El job solo corre en push a `develop`, después de que el paquete del commit exacto se arma. Pasa el paquete
por stdin al wrapper, con el commit como comando SSH. La llave se escribe en un archivo 600 que se borra al
final, y no se imprime en el log.

## Despliegue a producción (GitHub Actions)

Decisión del dueño (05/11/2026): producción se despliega de forma automática con GitHub Actions, con la misma
cadena que staging. Estado: **preparado en el repo; el job nunca corrió, está apagado y nada de esto existe aún en
el servidor.** Instalar el release no cambia lo que ve el público: deja `madypack.service` escuchando en loopback.
Madypack.com.ar sigue donde esté su vhost hasta que DevOps lo apunte al release (el corte, que es otra decisión).

**Cómo funciona.** Un push a `main` corre el CI y arma el paquete del commit exacto (jobs `ci` y `paquete`).
Si `PRODUCCION_DEPLOY_HABILITADO` vale `true`, el job `desplegar-produccion` manda el paquete por un solo stream a
`deploy-madypack@<host>`, cuyo forced command es el wrapper, que llama al instalador por sudo. El instalador
verifica el SHA256, instala, reinicia `madypack.service`, comprueba `/api/salud` y, si falla, vuelve al release
anterior y el job termina en rojo. El primer commit desplegado va a ser el del merge de `develop` a `main`
(PR #54), **no** el `12b8233` que se había empaquetado para la copia manual.

**Compuerta y interruptor.** La compuerta es el merge a `main`: GitHub Free no ofrece *environments* con
aprobación en repos privados. Quien puede escribir en `main` puede desplegar a producción, así que conviene revisar
quién tiene permiso de escritura en el repo (decisión del dueño). El interruptor es la variable del repo: con
`PRODUCCION_DEPLOY_HABILITADO` en `false` o sin crear, el job queda `skipped`. Un push nuevo a `main` no cancela
una corrida en curso: se encola.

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
| Variable y secretos del repo | `STAGING_*` | `PRODUCCION_*` |
| Rama | `develop` | `main` |

`test_produccion_ejemplos.py` exige que `authorized_keys` y `sudoers` de producción sean los de staging con estos
nombres, así que lo probado para staging (sudoers, forced command, wrapper) vale para producción.

**Qué hace el dueño (GitHub).**

1. Generar un par ed25519 **nuevo y exclusivo de producción** (nunca reutilizar el de staging). La privada va solo
   al secreto `PRODUCCION_SSH_KEY` y se destruye después; la pública se entrega a DevOps.
2. Cargar los secretos del repo `PRODUCCION_SSH_KEY`, `PRODUCCION_HOST`, `PRODUCCION_PORT` y `PRODUCCION_HOST_KEY`
   (la línea de `known_hosts`, verificada contra la huella real del servidor). El job usa
   `StrictHostKeyChecking=yes`: nunca `=no`.
3. Crear la variable `PRODUCCION_DEPLOY_HABILITADO=true` **solo cuando el servidor esté listo**. Para apagarlo:
   `false` o borrarla.

**Qué hace DevOps (servidor), con OK previo del dueño.**

1. Cuenta `deploy-madypack`: shell `/bin/sh`, home `/var/lib/deploy-madypack`, `~/.ssh` y `authorized_keys` de root
   (ver "Configuración que debe quedar en el servidor"; el bloque `Match User` de `sshd` es el mismo con el
   nombre cambiado).
2. Copiar los scripts del commit a `/usr/local/sbin/` (root:root 0755) con los nombres de producción, y verificar
   su SHA256 contra el commit: `deploy/instalar.sh` → `madypack-install`, `deploy/wrapper-ssh.sh` →
   `deploy-madypack-ssh-wrapper`.
3. `/etc/madypack/instalar.env` (root:root 0644) desde `instalar.env.produccion.ejemplo`. Servicio y puerto ya
   vienen confirmados por DevOps (`madypack.service`, 8001); solo faltan los IDs de medición que confirme el dueño.
   La unidad tiene que poder arrancar con su `EnvironmentFile` (`/etc/madypack/produccion.env`): si no, el
   chequeo del primer despliegue falla y se revierte.
4. `/etc/sudoers.d/deploy-madypack` (0440) desde `sudoers.produccion.ejemplo`, validado con `visudo -cf`.
5. `authorized_keys` desde `authorized_keys.produccion.ejemplo` con la llave pública del paso 1 del dueño.
6. Recomendado antes de encender el interruptor: instalar una vez a mano un paquete conocido
   (`sudo /usr/local/sbin/madypack-install <commit>`) para validar sudo, el servicio y `/api/salud` en producción.

**Rollback.** El instalador conserva los últimos `MADY_CONSERVAR` releases. DevOps, con sudo:

```bash
sudo /usr/local/sbin/madypack-install --revertir <COMMIT_ANTERIOR>
```

Para frenar los despliegues automáticos sin tocar el servidor: `PRODUCCION_DEPLOY_HABILITADO=false`.

**Qué NO está verificado.** El job nunca corrió: este cambio todavía no está en GitHub. El YAML se validó con
PyYAML y las garantías (cuándo corre, qué secretos usa, a quién se conecta, verificación del host) con
`test_workflow_produccion.py`, pero `actionlint` no está instalado aquí y las expresiones `${{ }}` no pasaron por
un linter. Tampoco se probó el `sshd`, el sudoers real ni el forced command de la cuenta `deploy-madypack`
(a la fecha de este cambio la cuenta no existe en el servidor). El primer despliegue real valida todo eso.

## Datos reales del servidor (confirmados por DevOps, solo lectura)

| Concepto | Valor |
|---|---|
| Servicio | `staging-madypack.service` (hoy deshabilitado) |
| Usuario del servicio | `madypack-staging` (sin shell) |
| Puerto del backend | `8002` (loopback) |
| Workers | `2` |
| Carpeta de releases | `/opt/apache/staging-madypack` (hoy root:root con un index.html estático) |
| Base SQLite | `/var/lib/madypack-staging/madypack.db` (StateDirectory) |
| Archivo de entorno del servicio | `/etc/madypack-staging/staging.env` (root:madypack-staging 0640) |
| Cuenta de despliegue | `deploy-madypack-staging`, sin shell, home `/var/lib/deploy-madypack-staging` |
| Incoming | `/var/lib/deploy-madypack-staging/incoming` |
| Wrapper SSH (forced command) | `/usr/local/sbin/deploy-madypack-staging-ssh-wrapper` (copia de `deploy/wrapper-ssh.sh`) |
| Instalador | `/usr/local/sbin/madypack-staging-install` (copia de `deploy/instalar.sh`, root:root 0755) |
| Configuración del instalador | `/etc/madypack-staging/instalar.env` (root:root 0644, basado en `instalar.env.ejemplo`) |
| Vhost | `/opt/apache/conf/vhosts/staging.madypack.com.ar.conf`. Plantilla sincronizada: `deploy/vhost-staging.conf.ejemplo` (sección "Vhost de staging") |
| Apache | corre como `apache:webusers`; sirve detrás de Cloudflare con remoteip; `CONFIAR_PROXY=true` |
| Python | 3.6 y 3.11 instalados; **3.12 lo instala DevOps con dnf** (pendiente) |
| Disco | 6,8 GB libres: `MADY_CONSERVAR=3` |
| Recarga de Apache | `systemctl reload httpd`, tras `/opt/apache/bin/httpd -t` (solo si cambia el vhost) |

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
   - espera a que `http://127.0.0.1:8002/api/salud` responda con el commit nuevo;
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
- `/etc/madypack-staging/staging.env` (root:madypack-staging 0640), a partir de `staging.env.ejemplo`.
  Ahí van `SECRETO_IP` y `SMTP_CONTRASENA`. Nunca en el repo ni en el chat.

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

**Ruta `/enviar.php` (Issue #2):** el formulario de la página sigue con `action="enviar.php"`. El vhost hace
ProxyPass de `/enviar.php` hacia el backend (`http://127.0.0.1:8002/enviar.php`), con el mismo Basic Auth que `/api/`.
Ya no existe `frontend/enviar.php`: si Apache lo sirviera como archivo estático, el formulario seguiría con el PHP
viejo. Verificar que `/enviar.php` responde desde el backend (`303` por GET, y el JSON por POST con
`Accept: application/json`).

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
  doble y un /api/salud doble. Release nuevo, poda, **rollback**, SHA256 inválido, rutas `../`, enlaces,
  argumentos maliciosos, configuración de otro dueño o escribible, layout de permisos del release, PATH hostil.
- `backend/tests/deploy/test_wrapper.py` (21): `wrapper-ssh.sh` con el stream por stdin. Tar con un archivo
  extra, sin sha, nombres distintos, enlace, ruta `../`, truncado, exceso de tamaño, stream que no termina
  (timeout), pedidos inválidos, y **entorno hostil** (`LD_PRELOAD`, `BASH_ENV`, `PATH` con trampas).
- `backend/tests/deploy/test_config_staging.py` (3): `staging.env.ejemplo` tiene todas las variables de
  `Ajustes` y los valores decididos; la unidad arranca uvicorn en loopback con 2 workers.
- `systemd-analyze verify` sobre la unidad: solo falla porque el venv no existe aquí.
- shellcheck sobre `instalar.sh`, `wrapper-ssh.sh`, `run.sh`, `scripts/`.

## Verificado en el servidor (22/10/2026, corrida 39823089152)

Primer despliegue automático real, intento 3: release `5daf9b4` activo en staging, `/api/salud` responde con ese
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

- `POST /enviar.php` y `POST /api/cotizaciones` responden `{"ok":true}` y guardan la cotización.
- `GET /enviar.php` responde `303` a `/index.html#cotizar`.
- Cantidad menor a 1000: `422`, y no se guarda nada.
- Honeypot (campo `web` completo): `200` silencioso, y no se guarda nada.
- La IP queda guardada como hash de 64 caracteres, no en claro.
- Las cabeceras de seguridad llegan en las respuestas: las pone el vhost (ver la decisión de cabeceras en el
  código: el backend ya no las repite).

**Cómo se restaura el Basic Auth:** DevOps tiene un respaldo del vhost en el servidor. Restaurarlo y recargar Apache
(`/opt/apache/bin/httpd -t` y después `systemctl reload httpd`). La ruta exacta del respaldo la confirma DevOps; no
está escrita aquí. Hasta que se restaure, cualquiera puede llegar a `/api/` y a `/enviar.php`.

## Qué NO está verificado

- **Correo SMTP real.** El envío de cotizaciones y del mail de prueba (`probar-correo`) no se probó con la casilla
  real. Con `MAIL_HABILITADO=false` las cotizaciones quedan pendientes.
- **Basic Auth con credencial** en `/api/` y en `/enviar.php`: retirado hoy (ver arriba). Hay que probarlo con
  credencial válida y con una inválida antes de dar el sitio por terminado.
- **Rollback en el servidor real** (`instalar.sh --revertir`). Está probado con dobles de `systemctl` y `/api/salud`,
  no en el servidor.
- **`run.ps1`**: sin PowerShell en la PC de desarrollo. Todos sus subcomandos son de revisión manual.
- **`visudo -cf`** sobre el sudoers: se usó el archivo en el servidor; no se corrió `visudo` aquí.
- **MIME, compresión y caché del vhost** en las respuestas reales, y `httpd -t` sobre la plantilla. La plantilla no se
  comprobó con `httpd -t` en esta PC.
- **Dos workers bajo carga real.** La prueba E2E tiene dos procesos, pero sin tráfico real. No se midió concurrencia.
- **Correo a MadyPack y confirmación al cliente**, con destinatarios reales. Hoy solo se probó que las cotizaciones se
  guardan.

## Preguntas abiertas

1. **Producción (`main`):** no tiene diseño de despliegue a propósito. Pendiente de decisión del dueño.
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
