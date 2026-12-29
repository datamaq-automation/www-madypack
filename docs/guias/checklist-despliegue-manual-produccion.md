# Checklist: despliegue manual de `main` a producción

Estado: 06/12/2026 (issue #494, épica mady#14). Decisión del dueño del 14/11/2026: el despliegue a producción sigue **manual**,
con `scripts/desplegar-produccion.sh` desde la PC del dueño; `DESPLEGAR` lo escribe solo el dueño. Sin secretos ni valores.
Cada paso que toca el servidor lleva OK previo del dueño y lo ejecuta DevOps. Producción corre `1ea63fe` (confirmar con
`readlink /opt/apache/madypack/current`, lectura de DevOps). Complementa `docs/guias/release-produccion.md` y `docs/guias/ci-local.md`.
Un release cualquiera suele traer muchos PR: tratarlo como release grande y leer el cuerpo del PR `develop` → `main`.

## Preparar (sin tocar el servidor)
1. **Qué se despliega.** El cuerpo del PR `develop` → `main` (borrador: `scripts/cuerpo-release.sh > cuerpo.md`, y se completa
   lo que está marcado `⟦A COMPLETAR⟧`). Anotar el commit activo actual (DevOps, solo lectura).
2. **Paquete e informe.** `scripts/release.sh preparar <commit de main>`: arma el paquete y `INFORME.md` con commit, SHA256 del
   paquete y del instalador, y hash de la portada. No se conecta a nada.
3. **CI en verde sobre ese commit.** `scripts/pre-merge.sh` antes del merge a `main`/`develop`; para el commit final,
   `CI_ESTRICTO=1 ./scripts/ci.sh` en un clon limpio (HEAD en ese commit, árbol limpio). Actions está apagado (22/11/2026);
   `desplegar-produccion.sh` vuelve a correr `ci.sh` al desplegar.
4. **Instalador del servidor = el del commit** (`scripts/verificar-instalador.sh`; el SHA256 lo informa DevOps con
   `sha256sum /usr/local/sbin/madypack-install` y va en `INFORME.md` para comparar). Si cambió, DevOps lo actualiza con OK
   del dueño **antes** de desplegar. (Automatizar este paso toca el servidor: decisión del dueño, no implementada.)
5. **Correo.** Confirmar en solo lectura (nombres, sin imprimir valores) que `MAIL_DESTINO` y `MAIL_RESPUESTAS` son
   `contacto@madypack.com.ar` (`docs/referencia/destinos-correo-por-entorno.md`) y que `MAIL_CONFIRMACION` sigue en `false` (#111).
   Para encenderla hace falta una versión posterior a la v2026.12.29, en cualquier entorno. `MAIL_DESTINO` lleva una sola dirección.
6. **Variables nuevas del release.** Todas opcionales con defecto seguro; comprobar que **no** estén cargadas por error:
   `ES_WHATSAPP` (en `instalar.env` y en el backend, deben valer lo mismo y activarse juntas (orden manual: primero backend y reinicio, después sitio y reinstalación; el chequeo automático ya no compara el backend, #124); `true` = WhatsApp directo, el sitio actual; `false` = Chatwoot; los nombres viejos `MADY_CTA_FILTRO`/`CTA_FILTRO` funcionan con aviso: renombrarlos),
   y las de Turnstile, Xubio y reseñas (`docs/guias/activacion-turnstile.md`). Mirar las plantillas
   `deploy/*.ejemplo` por variables nuevas (`cuerpo-release.sh` las lista).
7. **Respaldo.** Una copia reciente de la base de cotizaciones, con fecha, y que el timer de respaldo corre
   (`docs/referencia/estado-respaldo.md`). Obligatoria si el release cambia el esquema (las migraciones son aditivas y automáticas al
   arrancar; `cuerpo-release.sh` lista las líneas `CREATE`/`ALTER`). Nada de esto se imprime ni se copia fuera del servidor.
8. **Export y parte.** Avisar a `parte-diario` si cambia el esquema o los archivos de estado (`ultimo-respaldo-r2.json`, etc.).
9. **Línea base.** `scripts/verificar-sitio.sh https://madypack.com.ar --produccion` (guardar la salida; con
   `--verificar-despues` la corre el despliegue).
10. **Momento.** Horario de poco tráfico, el dueño presente, sin Ads cambiando campañas ese día.
11. **Ensayo.** `scripts/desplegar-produccion.sh --simular …`: hace las comprobaciones sin conectarse y muestra el resumen.

## Configuración local (una vez, en la PC del dueño)
`~/.config/madypack/despliegue.env`, modo 600, **fuera del repo**: `HOST`, `PUERTO`, `LLAVE` (ruta, nunca el contenido),
`KNOWN_HOSTS`, `SHA256_INSTALADOR` y `URL_SITIO`. Lo lee `desplegar-produccion.sh` (la línea de comandos manda sobre el archivo).

## Durante
12. `scripts/desplegar-produccion.sh --verificar-despues [--commit HASH40]` (con la configuración local no hacen falta más
    argumentos). Escribir `DESPLEGAR` solo después de leer commit, asunto y resultado del CI local. El instalador reinicia
    el servicio y espera que `/api/health` informe el commit; si falla, **revierte solo** (código 1). Si el despliegue
    sale bien pero la verificación posterior falla, el código es 4: decidir el rollback.

## Después
13. `readlink /opt/apache/madypack/current` = commit desplegado; `systemctl status madypack.service` activo; `curl -4` a la
    portada y a `/api/health` (commit esperado, solo local); `scripts/verificar-sitio.sh … --produccion` igual que la línea
    base. Probar 301/410 (`/contacto/`, `/terminos-y-condiciones/`) y que el formulario carga.
    **Indexación (INDEXABLE), solo lectura:** en la salida del despliegue, `indexación generada: INDEXABLE=true`; si dice
    `false` o falta, es un fallo. Después, `robots.txt` sin `Disallow: /` bajo `User-agent: *`, `sitemap.xml` 200 y la portada
    con `<meta name="robots" content="index, follow…">` (`deploy/LEEME.md`, «Verificación de indexación»).
14. **Envío de prueba** con datos ficticios (avisar a MadyPack): llega a `contacto@`, el cliente **no** recibe confirmación
    (`MAIL_CONFIRMACION=false`) y el export del día cuenta el envío.
15. Mirar el log del servicio y de Apache unos minutos (errores 5xx, rechazos nuevos). Avisar a El Maizal para revisar.
16. Registrar el commit nuevo en `docs/` (estado de despliegue) y en #51.

## Rollback
- Falla del instalador: vuelve solo al release anterior; revisar la salida.
- Problema detectado después: DevOps, con OK del dueño, `madypack-install --revertir <commit anterior de 40 hex>` (el release
  anterior sigue en `releases/`), y repetir los pasos 13 y 14.
- Esquema: los cambios son aditivos (columnas con `DEFAULT` y tablas nuevas con `CREATE TABLE IF NOT EXISTS`); el código
  anterior los ignora, así que no hace falta restaurar la base. Si hiciera falta, se usa el respaldo del paso 7, con OK del dueño.
- Modo `true` del CTA o R2: volver `ES_WHATSAPP` a `true` (WhatsApp directo) en ambos lados y reinstalar; R2: desactivar el timer y borrar `r2.env`.
