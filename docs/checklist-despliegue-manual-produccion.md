# Checklist: despliegue manual de `main` a producción (~100 commits de golpe)

Estado: decisión del dueño del 14/11/2026: el despliegue a producción sigue **manual**, con
`scripts/desplegar-produccion.sh` desde la PC del dueño. El despliegue automático (PR #158) queda en espera hasta que
el plan de GitHub permita proteger `main`. Sin secretos ni valores. Cada paso que toca el servidor lleva OK previo del
dueño y lo ejecuta DevOps. Producción corre `5b20fcf` (08/11); el salto trae todo lo mergeado desde entonces, así que
conviene tratarlo como un release grande. Complementa `docs/RELEASE-PRODUCCION.md` y `docs/checklist-despliegue-spec-09.md`.

## Antes
1. **Qué se despliega.** `git fetch` y `git log --oneline 5b20fcf..origin/main | wc -l`; leer los PR del salto. Anotar el
   commit activo actual: `readlink /opt/apache/madypack/current` (DevOps, solo lectura).
2. **CI local en verde** sobre el commit a desplegar: `git checkout <commit>` (HEAD en ese commit, árbol limpio) y
   `./scripts/ci.sh`. El CI de GitHub está apagado por decisión del dueño (22/11/2026); el script lo vuelve a correr al desplegar.
3. **Instalador del servidor = el del commit** (`scripts/verificar-instalador.sh`; el SHA256 lo informa DevOps con
   `sha256sum /usr/local/sbin/madypack-install`). Si cambió desde el 05/11, DevOps lo actualiza con OK del dueño.
4. **Correo.** Confirmar en solo lectura (nombres, sin imprimir valores) que `MAIL_DESTINO` y `MAIL_RESPUESTAS` son
   `contacto@madypack.com.ar` (verificado el 05/11; `docs/destinos-correo-por-entorno.md`) y que **`MAIL_CONFIRMACION`
   sigue en `false`** (#111): el despliegue no debe reactivar la confirmación al cliente.
5. **Variables nuevas.** Las funciones nuevas son inertes sin sus claves: `TURNSTILE_SECRET` / `MADY_TURNSTILE_SITEKEY`
   (#156), `XUBIO_API_URL` / `XUBIO_API_TOKEN` (valor estimado), clave de reseñas. Comprobar que **no** estén cargadas
   por error (el orden de Turnstile importa: `docs/activacion-turnstile.md`). Mirar plantillas `deploy/*.ejemplo` por
   variables nuevas desde el 08/11.
   **Dependencia nueva (PyYAML 6.0.3, costeo/precios, si #161 está en el release):** el instalador, cuando cambian los
   requisitos, corre `pip install --only-binary=:all: --require-hashes` contra PyPI (`deploy/instalar.sh`): el servidor
   necesita salida a PyPI, como ya la usó para las demás; no hace falta llevar el wheel a mano. Confirmar esa salida antes
   (DevOps, solo lectura). El sitio **no importa** el costeo ni PyYAML: sin `PARAMETROS_COSTOS_RUTA` (ni el archivo
   `/etc/madypack/parametros-costos.yaml`, 0600) la web y el formulario arrancan y funcionan igual; solo el generador de la
   lista de precios queda inactivo y falla con un mensaje claro. El YAML debe existir antes de usar el generador, no antes
   de desplegar.
6. **Respaldo.** Una copia reciente de la base de cotizaciones, con fecha, y confirmar que el timer de respaldo corre
   (`docs/estado-respaldo.md`). Nada de esto se imprime ni se copia fuera del servidor.
7. **Esquema y export.** Este release **sí cambia el esquema de la base**, de forma aditiva y automática al arrancar la
   app: `ALTER TABLE cotizaciones ADD COLUMN valor_estimado` (nullable) y `CREATE TABLE IF NOT EXISTS rechazos`. No hay
   que correr nada a mano, pero el respaldo del paso 6 es **obligatorio** antes de desplegar. El export instalado puede
   ser v1: el release trae el v4 y su unidad (ver `docs/export-cotizaciones.md`). Avisar a `parte-diario` del cambio de esquema.
8. **Línea base.** `curl -4 -I https://madypack.com.ar/`, `curl -4 https://madypack.com.ar/api/salud` y
   `scripts/verificar-sitio.sh https://madypack.com.ar --produccion` (guardar la salida).
9. **Momento.** Horario de poco tráfico, el dueño presente, y sin Ads cambiando campañas ese día.
10. **Ensayo.** `scripts/desplegar-produccion.sh ... --simular` (hace las comprobaciones sin conectarse).

## Durante
11. `scripts/desplegar-produccion.sh --llave RUTA --known-hosts RUTA --host HOST --puerto PUERTO --sha256-instalador SHA`
    (escribir `DESPLEGAR` solo después de leer commit, asunto y el resultado del CI local). Sin `gh`: arma el paquete
    con `scripts/empaquetar.sh` desde el commit exacto. El instalador reinicia el servicio y espera que
    `/api/salud` informe el commit; si falla, **revierte solo** (código de salida 1).

## Después
12. `readlink /opt/apache/madypack/current` = commit desplegado; `systemctl status madypack.service` activo.
13. `curl -4 -I` a la portada y `curl -4` a `/api/salud` (commit esperado); `scripts/verificar-sitio.sh ... --produccion`
    igual que la línea base. Probar 301/410 (`/contacto/`, `/terminos-y-condiciones/`) y que el formulario carga.
    **Indexación (INDEXABLE), solo lectura:** en la salida del despliegue, la línea `indexación generada: INDEXABLE=true en …`
    (la imprime `cotizaciones.infrastructure.indexacion`); en producción tiene que decir `true`, y si dice `false` o falta
    la línea, es un fallo (el instalador toma `false` si la variable no está). Después, con `curl -4`:
    `robots.txt` sin `Disallow: /` bajo `User-agent: *` (solo bloqueos por bot), `sitemap.xml` 200 y la portada con
    `<meta name="robots" content="index, follow…">`. Ver `deploy/LEEME.md`, "Verificación de indexación". No se imprime
    `instalar.env` ni ningún valor de secretos.
14. **Envío de prueba** con datos ficticios (queda un registro: avisar a MadyPack): llega a `contacto@`, el cliente **no**
    recibe confirmación (`MAIL_CONFIRMACION=false`) y el export del día cuenta el envío.
15. Mirar el log del servicio y de Apache unos minutos (errores 5xx, rechazos nuevos). Avisar a El Maizal para revisar.
16. Registrar el commit nuevo en `docs/` (estado de despliegue) y en #51.

## Rollback
- Falla del instalador: vuelve solo al release anterior; no hay que hacer nada más que revisar la salida.
- Problema detectado después: DevOps, con OK del dueño, `madypack-install --revertir <commit anterior de 40 hex>` (el
  release anterior sigue en `releases/`), y repetir los pasos 12 a 14.
- El esquema cambia de forma aditiva (columna `valor_estimado` nullable y tabla `rechazos`). El rollback al release
  anterior es compatible: el código anterior no usa la columna ni la tabla nuevas, así que no hace falta restaurar la
  base. Si hiciera falta restaurarla, se usa el respaldo del paso 6, con OK del dueño.
