# Plan de release: develop → main (producción)

**Versión vigente (17/12/2026):** producción corre `main` en `cd8574d` (release `2026-12-17-2`, PR #432, etiqueta `v2026.12.17-2`), desplegada el 17/12/2026 a las 16:56 (corrida 50143764802). **Versión anterior, para volver atrás:** `ca074d8` (release `2026-12-17`, PR #428, etiqueta `v2026.12.17`).

Histórico, estado al 09/11/2026. Producción corría `main` en `5b20fcf`; `develop` estaba en `65fb361` (18 commits de
diferencia, 8 merges). Este documento es un plan: no ejecuta nada. El despliegue lo hace el dueño con
`scripts/desplegar-produccion.sh` según `deploy/LEEME.md`, sección "Despliegue a producción". Cada paso que
toca el servidor necesita OK previo del dueño.

Reglas de ramas, etiquetas y merges: ver [flujo-de-ramas.md](flujo-de-ramas.md). Este plan no repite esa parte.

## 1. Qué contiene develop y no está en producción

| PR | Qué cambia | Riesgo para el público |
|---|---|---|
| #97 | Caché de la medición: los assets llevan versión del commit (import map, `?v=`) | Bajo |
| #99 | Formato de log `combined_cip` (include + doc del vhost) | Ninguno (solo logs) |
| #100 | Clasificador de canal de origen (`domain/canales.py`) | Ninguno (dominio puro) |
| #101 | Export diario v2 con `por_canal` (`VERSION_ESQUEMA = 2`) | Ninguno para el público; cambia el JSON que lee mady-hub |
| #102 | Referrer normalizado (google, redes, IA) en la atribución | Ninguno (dato interno) |
| #103 | Regla de ramas en `AGENTS.md` | Ninguno |
| #105 | Límite por hora con IPv6 agrupado por /64 | Bajo: más estricto para IPv6 |
| #106 | Rechazo de POST `Sec-Fetch-Site: cross-site` | Bajo: un formulario de otro sitio recibe 403 |

Fuera de este release (no mergeados): #104 (SEO/GEO de la portada, requiere revisión de textos y
afirmaciones del dueño), #107 (tope de confirmaciones por dirección), #108 (tiempo de relleno obligatorio en el
camino con JavaScript). Si alguno se mergea antes del release, se suma a esta lista.

## 2. Variables de entorno

Dos archivos en el servidor: `/etc/madypack/instalar.env` (instalador) y `/etc/madypack/produccion.env` (backend).
El plan no pide cambiar ningún valor que no esté ya en las plantillas de `deploy/`. DevOps verifica con
`grep -o '^[A-Z_]*='` (solo nombres) y **no** imprime valores.

| Variable | Valor esperado | Archivo | Quién |
|---|---|---|---|
| `ENTORNO` | `prod` | produccion.env | DevOps (verificar) |
| `SECRETO_IP` | no vacío (obligatorio en prod) | produccion.env | ya cargado; no rotar sin plan |
| `CONFIAR_PROXY` | `true` | produccion.env | DevOps (verificar) |
| `PROXIES_CONFIABLES` | `127.0.0.1,::1` | produccion.env | DevOps (verificar) |
| `MAIL_HABILITADO` | `true` | produccion.env | ya cargado (probado el 05/11) |
| `MAIL_REMITENTE` / `SMTP_USUARIO` | `cotizacion@madypack.com.ar` | produccion.env | ya cargado |
| `MAIL_DESTINO` / `MAIL_RESPUESTAS` | `contacto@madypack.com.ar` | produccion.env | ya cargado |
| `SMTP_HOST` / `SMTP_PUERTO` / `SMTP_STARTTLS` | `<host-del-servidor>` / `587` / `true` | produccion.env | ya cargado |
| `SMTP_CONTRASENA` | cargada | produccion.env | dueño (nunca por chat) |
| `CONSENTIMIENTO_VERSION` | **bloqueante del dueño**: hoy `sin-definir` en la plantilla | produccion.env | dueño decide el texto y la versión |
| `ORIGEN_COTIZACIONES` | `sin-marcar` (plantilla) o el valor que decida el dueño | produccion.env | **bloqueante del dueño** |
| `RETENCION_COTIZACIONES_MESES` | sin definir en el servidor (usa el default `12`) | produccion.env | **pendiente del dueño**: no hay job de retención en producción. La política publicada ya dice 12 meses |
| `INDEXABLE` | `true` | instalar.env | ya en la plantilla de producción |
| `MADY_GA4` | `G-ZTLJP9L1W3` | instalar.env | **no se carga en el sitio** (diseño vigente): GA4 se dispara desde el contenedor GTM-WGDHKRW8. Cargarlo también en el sitio duplicaría eventos. Verificada por el dueño en Analytics (`G-MMGJ94QTB5` no es de madypack) |
| `MADY_META_PIXEL` | `323105700566871` | instalar.env | **no se carga en el sitio** (diseño vigente): Meta se configura en GTM-WGDHKRW8 |
| `MADY_GOOGLE_ADS` | `AW-18011221976` | instalar.env | **no se carga en el sitio** (diseño vigente): las conversiones de Ads se disparan desde GTM-WGDHKRW8 |
| `MADY_ADS_CONVERSION` / `MADY_ADS_CONVERSION_FORMULARIO` | etiquetas de conversión de WhatsApp y del formulario | instalar.env | ya activas (DevOps, 11/11: definidas con valor, solo nombres verificados) |
| `MADY_GTM` | `GTM-WGDHKRW8` | instalar.env | **única vía de medición del sitio** (`gtm` en el `medicion-config.js` publicado). Es el contenedor que carga GA4, Ads y Meta. En la plantilla `deploy/instalar.env.produccion.ejemplo` queda comentada: `test_medicion_de_produccion_es_solo_gtm` exige que GTM esté comentada en la plantilla |
| `MADY_CLARITY` | comentada | instalar.env | fuera de este release |
| `MADY_RAMA` / `MADY_CONSOLA` | `main` / `0` | instalar.env | ya en la plantilla |

Medición (diseño vigente): GTM es la única vía de medición del sitio. El contenedor `GTM-WGDHKRW8` carga GA4, Google Ads y Meta; el sitio no carga esas etiquetas directas, porque duplicarían eventos. Verificado el 17/12 con GET público: `medicion-config.js` trae solo `gtm`. Clarity queda fuera de este release.
La plantilla `deploy/instalar.env.produccion.ejemplo` refleja este diseño: GA4, Meta, Ads y GTM comentados, como exige el test `test_medicion_de_produccion_es_solo_gtm`.

## 3. Esquema y datos

- **SQLite:** sin cambios de esquema entre `main` y `develop` (`adapters/persistencia/sqlite.py` no cambió).
  Las columnas de atribución ya existen en producción. No hay migración ni script de datos.
- **Export diario y parte-diario:** producción corre `releases/6f3e6d8` de parte-diario, que ya lee el export v2.
  El próximo despliegue de parte-diario (esquema 2) es aparte y no bloquea este release.
- **Export diario:** el timer y la unidad (`deploy/madypack-export-cotizaciones.*`) no cambian. Cambia el
  contenido del JSON: la versión 2 agrega `por_canal`. El lector ya acepta v2 (ver punto anterior).
- **Respaldo:** antes de desplegar, respaldo manual de la base con la unidad `madypack-respaldo`
  (no con `respaldar_base` a mano; ver `deploy/LEEME.md`, "Respaldo manual antes de un despliegue").

## 4. Pasos de despliegue (manual)

Producción no tiene despliegue automático: el dueño lo dispara desde su PC.

1. **Previo (sin tocar el servidor):** CI de `main` en verde para el commit a desplegar; dueño revisa los
   bloqueantes de la sección 2 (consentimiento, origen y retención).
2. **Respaldo** de la base (unidad `madypack-respaldo`, OK del dueño).
3. **Instalador:** comparar el SHA256 de `/usr/local/sbin/madypack-install` con el de `deploy/instalar.sh` en
   `main`. Hoy `deploy/instalar.sh` no cambió desde `5b20fcf`, así que no debería hacer falta copiarlo; si
   coincide, no se toca.
4. **Despliegue:** `scripts/desplegar-produccion.sh --llave RUTA --known-hosts RUTA --host HOST --puerto PUERTO
   --sha256-instalador SHA --commit <HASH40>` (primero con `--simular`). Confirmar escribiendo `DESPLEGAR`.
5. **Verificación en el servidor** (DevOps, con `curl -4`):
   - `https://madypack.com.ar/api/health` → 200 con el commit nuevo.
   - `https://madypack.com.ar/robots.txt` → sin `Disallow: /` (con `INDEXABLE=true` se genera la política A).
   - `https://madypack.com.ar/sitemap.xml` → existe y lista las URLs canónicas.
   - Formulario, sin guardar nada: `POST /api/cotizaciones` con `Sec-Fetch-Site: cross-site` → 403; con datos
     inválidos → 422. **No enviar un formulario real** en producción: manda mail a `contacto@` y guarda una
     cotización. Un envío de prueba real solo con OK del dueño y con un dato que se pueda borrar.
   - `ENTORNO` y `CONFIAR_PROXY` correctos (ver sección 2) sin imprimir valores.
   - Medición: en el navegador, sin aceptar el aviso no se cargan `googletagmanager.com` ni `fbevents.js`;
     después de aceptar, sí. Verificar también que el rechazo carga la página sin medición.
   - `combined_cip` en el access log (IP de la conexión al final de cada línea).
6. **Después:** avisar al dueño el resultado; el export v2 del día siguiente (06:00) se revisa en `mady-hub`.

## 5. Rollback

- **Código:** `sudo /usr/local/sbin/madypack-install --revertir <COMMIT_ANTERIOR>` (DevOps, con sudo). `<COMMIT_ANTERIOR>`
  tiene que ser el hash completo de 40 caracteres: `deploy/instalar.sh` rechaza un hash corto (por ejemplo `ca074d8`).
  Para volver a `ca074d8`: `ca074d845001e7d946356f219d9605d3ac62b667`. El instalador conserva los últimos
  `MADY_CONSERVAR` releases; la versión anterior a `ca074d8` es `cc3b1de` (confirmar con
  `ls /opt/apache/madypack/releases` antes).
- **Base:** sin migraciones, el rollback no toca datos. Las cotizaciones guardadas con v2 siguen siendo válidas
  para v1.
- **Export:** los JSON v2 escritos después del release quedan en `/var/lib/madypack-exportes`. El lector ya acepta v2, así que un rollback no los deja ilegibles.
- **Límites:** el rollback automático del instalador no está probado en producción (ver `deploy/LEEME.md`).

## 6. Qué avisar al dueño antes (cambios en el servidor)

1. Respaldo de la base (copia, OK previo).
2. Despliegue del release (cambia `current` y reinicia `madypack.service`).
3. Verificación de `ENTORNO`, `CONFIAR_PROXY` y `PROXIES_CONFIABLES` en `produccion.env` (lectura, sin valores).
5. Decisiones del dueño que bloquean: `CONSENTIMIENTO_VERSION`, `ORIGEN_COTIZACIONES`, retención, y si
   #104/#107/#108 entran en este release.

Son **dos** pasos que cambian el servidor (respaldo y despliegue). El resto es lectura.
