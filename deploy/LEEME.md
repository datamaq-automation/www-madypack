# Despliegue a staging: BORRADOR para DevOps

Estado: **borrador, no aplicado en ningún servidor.** Todo lo de esta carpeta es para revisión de
DevOps. El repo no despliega nada solo: el job de despliegue de `.github/workflows/ci.yml` está
comentado.

Rama `develop` → staging.madypack.com.ar (futuro). Rama `main` → madypack.com.ar (futuro, **no se
diseñó ningún despliegue a producción**; producción sigue siendo WordPress).

## Archivos

| Archivo | Qué es |
|---|---|
| `instalar.sh` | Instalador de releases que corre en el servidor como forced command. |
| `madypack-staging.service` | Unidad systemd del backend (usuario sin privilegios, loopback). |
| `vhost-staging.conf.ejemplo` | Fragmento de Apache: frontend desde `current/`, `/api/` por proxy, Basic Auth. |
| `authorized_keys.ejemplo` | Línea de la clave restringida (`command=`, sin pty ni reenvíos). Sin llaves reales. |
| `despliegue-staging.env.ejemplo` | Configuración de `instalar.sh` (`MADY_CONFIG`), propiedad de root. |

## Flujo completo

1. Se hace push a `develop`. `ci.yml` corre `./scripts/ci.sh` con Python 3.12.
2. Si el CI pasa, el job `paquete` arma `madypack-backend-<commit>.tar.gz` con `git archive` del
   commit exacto, agrega `VERSION` con el commit y calcula `.sha256`. Los sube como artefacto.
3. (**pendiente**) El paquete y su `.sha256` llegan a `incoming/` del servidor. El mecanismo lo
   define DevOps (ver "Preguntas abiertas").
4. (**pendiente**) El job de despliegue, con el entorno `staging` y solo en `develop`, ejecuta por SSH:
   `instalar <commit>`. La clave restringida solo permite ese comando.
5. `instalar.sh`:
   - valida el pedido (`SSH_ORIGINAL_COMMAND` con dos palabras y commit de 40 hexadecimales) y la configuración;
   - toma un lock (`flock`), así no hay dos despliegues a la vez;
   - verifica el SHA256 del paquete contra su `.sha256` y que el nombre coincida;
   - rechaza rutas absolutas, `..`, enlaces y especiales en el tar, y que `VERSION` no coincida con el commit;
   - extrae en `releases/<commit>/` (si ya existe, lo reutiliza);
   - crea o actualiza `venv/` solo si cambió `backend/requirements.txt` (hash guardado);
   - cambia `current` con `ln` + `mv -T` (atómico);
   - reinicia **solo** `MADY_SERVICIO` (con `sudo -n systemctl restart`);
   - espera a que `http://127.0.0.1:<puerto>/api/salud` responda con `"commit":"<commit>"`;
   - si el chequeo falla, vuelve `current` al release anterior, reinicia y verifica que responda;
   - si todo está bien, borra el paquete de `incoming/` y conserva los últimos `MADY_CONSERVAR` releases
     (nunca borra el actual).
6. Un chequeo externo puede repetir `curl https://staging.madypack.com.ar/api/salud` (con Basic Auth)
   para ver el commit desplegado.

## Qué debe preparar DevOps

- **Rutas y puerto a confirmar:** `/opt/apache/staging-madypack` (placeholder), y el puerto del backend
  (8002 u 8100; el ejemplo usa 8100). Cambiarlos en `despliegue-staging.env.ejemplo`, en la unidad y en el vhost.
- **Usuarios:**
  - `madypack-staging`: ejecuta el backend. Sin shell de administración ni home.
  - `madypack-deploy`: recibe las conexiones SSH y ejecuta `instalar.sh`. Dueño de `releases/`, `current` y `venv/`.
- **Archivo de configuración** `/etc/madypack/despliegue-staging.env` (root:root 0644, basado en el ejemplo).
- **Archivo de secretos del servicio** `/etc/madypack/staging.env` (root:madypack-staging 0640): `ENTORNO=prod`,
  `SECRETO_IP`, `RUTA_BASE_DATOS=/opt/apache/staging-madypack/datos/madypack.db`, `CONFIAR_PROXY=true`,
  `SMTP_*` y `MAIL_*`. Nunca va en el repo ni en el release.
- **sudoers acotado** para `madypack-deploy`, solo ese comando:
  `madypack-deploy ALL=(root) NOPASSWD: /usr/bin/systemctl restart madypack-staging.service`
- **sshd:** la clave del job va en `authorized_keys` con la línea de `authorized_keys.ejemplo`.
  Recomendado: `PasswordAuthentication no` para esa cuenta, `AllowUsers madypack-deploy`.
- **Known hosts:** la línea de `known_hosts` del servidor va al secreto `DEPLOY_HOST_KEY` del entorno
  `staging` de GitHub, y se verifica a mano antes de usarla.
- **Secretos de GitHub** (entorno `staging`, solo para `develop`): `DEPLOY_SSH_KEY`, `DEPLOY_HOST`,
  `DEPLOY_PORT`, `DEPLOY_HOST_KEY`.
- **Dependencias del servidor:** `python3.12`, `curl`, `flock` (util-linux), `sha256sum`, `tar`, `sudo`.
- **Apache:** `mod_proxy`, `mod_proxy_http`, `mod_headers`, `mod_auth_basic`, `mod_rewrite` (para el `.htaccess`
  de `frontend/`) y `AllowOverride` acorde.

## Cómo se prueba (lo que sí está probado)

Desde la raíz del repo:

```bash
./scripts/ci.sh      # incluye shellcheck de deploy/instalar.sh y las pruebas de despliegue
```

`backend/tests/deploy/test_instalar.py` ejecuta `instalar.sh` de verdad en una carpeta temporal, con
un `systemctl` doble y un `/api/salud` doble en un hilo local. Cubre:

- release nuevo activado y verificado;
- poda de releases viejos respetando `MADY_CONFIG`;
- **fallo del chequeo y rollback** al release anterior;
- fallo sin release anterior (mensaje claro, sin tocar `current`);
- SHA256 inválido, `.sha256` de otro archivo y `VERSION` que no coincide;
- rutas inseguras (`../`) y enlaces dentro del tar;
- argumentos maliciosos (`../`, `;`, `$(...)`, mayúsculas, longitudes raras, dos argumentos) → salida 2;
- `SSH_ORIGINAL_COMMAND` con comandos extra → salida 2;
- configuración inválida (rutas relativas, `..`, servicio sin `.service`, puerto no numérico, URL de salud fuera de loopback);
- configuración desde `MADY_CONFIG`.

## Qué NO está verificado

- **No se probó en un servidor real.** Ni `systemd` (solo `systemd-analyze verify` sobre la unidad, que
  reporta solo las rutas placeholder), ni Apache, ni `sshd` con la forced command, ni `sudo -n`.
- **El job de despliegue está comentado y no se probó** con GitHub Actions (no hay `actionlint` local).
- **El mecanismo de subida a `incoming/` no existe todavía.** La clave con `command=` no permite `scp`.
- **`pip install` con los requisitos reales** en el servidor no se corrió (las pruebas usan `requirements.txt` vacío).
- **El rollback se probó con dobles** (`systemctl` y `/api/salud` falsos), no con un servicio que falle de verdad.
- **La protección de `systemd`** (`ProtectSystem=strict`, `ReadWritePaths`) no se comprobó: falta ver que el
  backend arranque con esas restricciones (la base de datos debe estar en `ReadWritePaths`).
- **Basic Auth y certificados** del vhost son placeholders.

## Preguntas abiertas

1. **¿Cómo llega el paquete a `incoming/`?** Con la clave de `command=` no hay `scp`. Opciones: (a) una
   segunda clave, con `internal-sftp` chroot restringido solo a `incoming/`; (b) el propio job envía el tar
   por stdin a un segundo forced command. Hay que elegir antes de activar el job.
2. **Rutas, puerto y nombre del servicio** de staging (ver arriba).
3. **¿Se usa `madypack-deploy` como dueño de `current/`** o se separa el usuario que despliega del que ejecuta?
4. **¿`CONFIAR_PROXY` y Basic Auth** en el mismo vhost, o el Basic Auth va solo en el frontend?
5. **¿Staging necesita `noindex`?** El vhost de ejemplo lo pone; el `.htaccess` del frontend también.
6. **Retención de `incoming/`** y de releases (`MADY_CONSERVAR=5` por defecto).
7. **Destino de producción** (`main`): el diseño no lo cubre a propósito.
