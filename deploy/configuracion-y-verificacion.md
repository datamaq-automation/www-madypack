# Configuración del servidor y verificación

Volver a [Despliegue a staging y a producción](LEEME.md).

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

