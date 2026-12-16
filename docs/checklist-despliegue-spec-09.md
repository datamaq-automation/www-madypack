# Checklist de despliegue: valor estimado de las conversiones (SPEC 09, T10)

Estado: **lista de pasos, sin ejecutar**. Sin secretos ni valores: los valores los carga el dueño en el servidor.
Todo paso que toca el servidor lleva la marca **[requiere OK del dueño]** y lo ejecuta DevOps. madypack.com.ar es
producción: antes y después de cada cambio, `curl -4` a `https://madypack.com.ar/` y a `/api/health`.

## 0. Qué se despliega
- Código (en `develop`/`main` según el PR): dominio y caso de uso del valor, columna `valor_estimado`, respuesta del
  POST con `valor_estimado` e `id_transaccion`, `medicion.js` con `value`/`currency`/`transaction_id`, `PreciosXubio` y
  su cableado, y el export v3 (`valor_estimado_total`, `cotizaciones_sin_valor`).
- Mientras no se carguen `XUBIO_API_URL` y `XUBIO_API_TOKEN`, la fuente es `SinPrecios`: el valor queda null y el
  sitio se comporta como antes. Desplegar el código no activa el valor; activarlo es un paso aparte (sección 3).
- El export instalado en el servidor es **v1** (sin `por_canal`): desplegar el export v2/v3 es parte de este despliegue
  (código nuevo del release más el timer ya instalado; ver `docs/export-cotizaciones.md`).

## 1. Prerrequisitos, en orden
1. **D-09-3 resuelta**: ¿el precio de la lista de Xubio incluye IVA? SPEC 09 exige **sin IVA**. Si lo incluye, decidir
   el criterio (dividir por 1+IVA con la alícuota de la lista, o usar otra lista) antes de seguir. Decisión del dueño.
2. **`xubio-api` con la lista de precios sincronizada** y accesible por loopback (`127.0.0.1`, puerto asignado) desde el
   proceso de madypack. **[requiere OK del dueño]** (instancia en el servidor).
3. **Asignación de `producto_id`** de Xubio a las 80 combinaciones en
   `backend/src/adapters/cotizaciones/precios/correspondencia_xubio.json`, y `lista_precio_id`. Es un PR del repo (sin
   secretos). Una combinación sin `producto_id` queda sin precio y la cotización sin valor.
4. **Variables del backend** en el servidor: `XUBIO_API_URL` y `XUBIO_API_TOKEN` (van juntas; el token lo carga el dueño,
   nunca por chat ni en el repo). **[requiere OK del dueño]**
5. **Etiquetas de Ads cargadas**: `MADY_GOOGLE_ADS`, `MADY_ADS_CONVERSION` y `MADY_ADS_CONVERSION_FORMULARIO` en
   `instalar.env`; DevOps las informó activas el 11/11 (confirmar de nuevo, solo lectura, sin mostrar valores).
6. **Instalador del servidor = el del commit** (`scripts/verificar-instalador.sh`; ver `deploy/LEEME.md`). **[requiere OK del dueño]**
   si hay que actualizarlo.
7. **Acción de conversión en Google Ads** configurada para usar el valor enviado por la etiqueta (no un valor fijo) y
   para contar una conversión por `transaction_id`. Se revisa en la cuenta de Ads (lo hace el dueño).

## 2. Despliegue del código (staging primero)
1. Antes: `curl -4 -I` a staging y a `/api/health`; anotar el commit activo. **[requiere OK del dueño]** el envío.
2. Enviar el release con `scripts/desplegar-staging.sh` (exige `--sha256-instalador`). **[requiere OK del dueño]**
3. Después: `curl -4` a `/api/health` y a la portada; el release activo es el pedido.
4. Verificaciones en staging, sin cargar aún las variables de Xubio:
   - Un envío de prueba (datos ficticios) responde `{ok:true, valor_estimado:null, id_transaccion}` y se guarda sin valor.
   - El formulario se ve y envía igual que antes.
5. Con las variables cargadas (sección 3), repetir con una combinación que tenga precio.
6. Producción: mismo orden, con `scripts/desplegar-produccion.sh` desde la PC del dueño. **[requiere OK del dueño]** cada paso.

## 3. Activar el valor (staging, luego producción)
1. Cargar `XUBIO_API_URL` y `XUBIO_API_TOKEN` y reiniciar el servicio de madypack. **[requiere OK del dueño]**
2. Verificaciones:
   - **Envío con precio**: una cotización de prueba con combinaciones que tienen `producto_id` guarda `valor_estimado`
     (entero, múltiplo de 100, sin IVA) y el POST lo devuelve. Verificar en el export del día
     (`valor_estimado_total` > 0) o en la base en solo lectura.
   - **Combinación sin precio**: una cotización con una combinación sin `producto_id` queda con `valor_estimado` null y
     el log registra cuál faltó. En el export suma a `cotizaciones_sin_valor`.
   - **Caída de `xubio-api`**: detener la instancia (o apuntar a un puerto cerrado) y enviar el formulario: responde
     `ok:true`, la cotización se guarda sin valor y el mail sale igual. Volver a levantarla. **[requiere OK del dueño]**
   - Mail y respuesta del POST sin demora notable (el timeout de la estimación es de 2 s).
3. `curl -4` a `/api/health` y a la portada después del reinicio.

## 4. Verificación en Google Ads
1. En el navegador (con consentimiento aceptado y `?probar-medicion=1` en staging) enviar el formulario de prueba.
2. En la consola de red, el evento `conversion` a `AW-…/<etiqueta>` lleva `value`, `currency=ARS` y `transaction_id`.
3. En Google Ads: Herramientas > Conversiones > la acción del formulario > estado y **diagnóstico**; usar la herramienta de
   diagnóstico/Tag Assistant para confirmar que la etiqueta dispara y recibe el valor. Revisar que el valor aparezca en
   "Valor de conversión" tras unas horas.
4. Repetir el envío (reintento): no debe contar dos conversiones con el mismo `transaction_id`.
5. Sin valor (combinación sin precio): la conversión se registra sin `value`.

## 5. Rollback
- **Apagar solo el valor (rápido, sin redeploy)**: quitar `XUBIO_API_URL` y `XUBIO_API_TOKEN` y reiniciar: vuelve a
  `SinPrecios`, el valor queda null. **[requiere OK del dueño]**
- **Volver al release anterior**: `madypack-install --revertir <COMMIT_ANTERIOR>` (ver `deploy/LEEME.md`).
  **[requiere OK del dueño]**
- **Base**: la columna `valor_estimado` es nullable y no se borra; revertirla es `DROP COLUMN valor_estimado`, no
  necesario para volver atrás.
- **Export**: si el lector falla con v3, volver al release anterior; los archivos v3 ya escritos no se reescriben.
- Después de cualquier rollback: `curl -4` a `/api/health` y a la portada, y un envío de prueba.
