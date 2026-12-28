# Corte de vhost y respaldos (producción)

Volver a [Despliegue a staging y a producción](LEEME.md).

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
   `src.infrastructure.cli.indexacion`). En producción tiene que decir `true` (`deploy/instalar.env.produccion.ejemplo`).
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

También compara los scripts en línea de la portada con la CSP (#50). Si falta un hash y la cabecera es de solo informe, sale
como `info` y no cambia el resultado; si es obligatoria, es una falla.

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
`src.infrastructure.cli.respaldar_base --destino /var/lib/madypack/respaldos --conservar 14 --cifrar-para /etc/madypack/respaldo-age.pub --destino-cifrado /var/lib/madypack-cifrados`: copia consistente de la base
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
Después hay que revisar si quedaron mails pendientes: el comando `src.infrastructure.cli.reenviar_pendientes` sin `--confirmar`
solo simula y cuenta; necesita el mismo entorno que el servicio (`/etc/madypack/produccion.env`, root:root 0600). Con ese archivo en 0600 se corre con `systemd-run --quiet --pipe --wait --collect -p User=madypack -p Group=madypack -p EnvironmentFile=/etc/madypack/produccion.env /opt/apache/madypack/venv/bin/python -m …` (igual que la prueba en seco del export; confirmado por DevOps). No cargar el archivo con `. archivo` en un shell: lo ejecuta como código. La base apartada (`madypack.db.roto-…`) tiene datos personales: se borra cuando el dueño lo decida, no antes.

**Si se perdieron la base y los respaldos de este servidor y solo queda la copia cifrada** (la de `vps-datamaq`): en la PC del dueño se descifra con la clave privada, se verifica con el mismo comando del paso 1 y se copia al servidor como `$R`; después se sigue desde el paso 2. Descifrado probado en local (cifra, descifra y la base queda íntegra); no se probó en el servidor.
```bash
age -d -i ~/.config/madypack/respaldo-age.txt -o madypack-AAAAMMDD-HHMMSS.db madypack-AAAAMMDD-HHMMSS.db.age
```

