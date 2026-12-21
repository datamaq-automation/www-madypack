# Precios por xubio-api (fuente `xubio`): qué hay, qué falta, qué carga el dueño

Glosario de costo, margen y precio: [margenes-glosario-y-flujo.md](margenes-glosario-y-flujo.md) (las definiciones viven allá).

Estado: **exploración** (23/11/2026). No cambia código ni servidor. Fuentes leídas: `xubio-api` (README, `docs/SIMULACION-PRECIOS.md`, `src/application/xubio/dtos/listas_precio.py`, `src/infrastructure/fastapi/app.py`, `scripts/sembrar_simulacion.py`, `datos_simulados/lista_precios.json`) y, en este repo, `backend/src/adapters/cotizaciones/precios/`.

Decisión del dueño (23/11/2026): la fuente de precios es **costos más margen** (decidido el 14/11), y se comunica con `xubio-api` en modo copia. La copia sirve la lista generada con el contrato de Xubio y www-madypack la consume con `PreciosXubio`.

## 1. Qué sirve xubio-api hoy
- **Endpoint:** `GET /v1/listas-precio/{lista_id}`, con `Authorization: Bearer <token>`. Solo lectura.
- **Forma de la respuesta** (normalizada, `dtos/listas_precio.py`):
  ```
  { "lista_precio_id": 9101, "nombre": "...", "moneda": "ARS", "iva": <alicuota o null>,
    "items": [ { "producto_id": 91001, "producto_nombre": "...", "codigo": "BOLSA-001",
                 "precio": 1234.5, "referencia": null } ] }
  ```
- **Lo que expone `iva`**: el número `alicuota` (`null` mientras el dueño no la defina). **No expone** `precios_incluyen_iva`. Ese dato vive en `datos_simulados/lista_precios.json` (`lista.iva.precios_incluyen_iva: false`, decidido el 20/11) y el sembrador lo valida, pero la API no lo devuelve.
- **Productos sin precio**: no aparecen como ítem (el sembrador los omite). Un lector ve "sin precio", no un 0.
- **Modo:** la instancia es `copia` (`XUBIO_MODO=copia`). Nunca escribe en Xubio.

## 2. Autenticación y configuración (solo nombres, sin valores)
- **Del lado de xubio-api** (servidor de la copia): `XUBIO_MODO`, `XUBIO_API_TOKEN` (y `XUBIO_API_TOKEN_ANTERIOR` para rotación), y la base de la copia. Viven en `/etc/xubio-api/xubio-api.env` (ver `docs/DESPLIEGUE-COPIA.md`).
- **Del lado de madypack** (consumidor): `XUBIO_API_URL` (https, o http solo a loopback) y `XUBIO_API_TOKEN` (el mismo token que acepta la copia). Ya existen en `Ajustes` (`xubio_api_url`, `xubio_api_token`, `xubio_api_timeout_seg`).

## 3. Cómo se genera la lista desde el costeador
1. `presupuestador.generar_lista_precios` (retirado: el generador legacy se borró; la lista v2 sale de composicion/lista_intercambio.py) (www-madypack) toma la plantilla `datos_simulados/lista_precios.json` de xubio-api, mapea cada producto por `codigo` (`BOLSA-001` a `BOLSA-080`) a su combinación (`combinacion_de_nombre`), y calcula el precio con `PreciosCostoMasMargen.lista_de_precios()` (costo + margen, sin IVA, cantidad de referencia).
2. La salida tiene `productos[].precio` y `estado` (`CARGADO` o `PENDIENTE`). **No incluye** el bloque `lista.iva` (`alicuota`, `precios_incluyen_iva`), que el sembrador exige antes de aceptar cualquier precio cargado.
3. Ese archivo se commitea en `xubio-api` (solo precios, sin costos ni margen) y el sembrador lo carga en la copia. Hoy, según el archivo versionado, **0 de 80 están cargados** (`version: 2`).

Parámetros que necesita el costeador (fuera del repo, `PARAMETROS_COSTOS_RUTA`): costos de papel, pegamento, máquina y mano de obra, cantidad de referencia y margen. Ver `docs/referencia/parametros-costos.md`.

## 4. Qué falta para que las 80 combinaciones tengan precio

| # | Qué falta | Dónde | Quién |
|---|---|---|---|
| 1 | Precios cargados (80 de 80) con el costeador, sin IVA | `xubio-api/datos_simulados/lista_precios.json` | Dueño (o el generador, con los parámetros) |
| 2 | Alícuota de IVA y `precios_incluyen_iva: false` | mismo archivo, `lista.iva` | Dueño (la alícuota no se infiere) |
| 3 | Correspondencia combinación → producto | `correspondencia_xubio.json`: `lista_precio_id` **null** y `producto_id` **null** en las 80 | Repo (este PR siguiente) |
| 4 | La copia en el servidor con la lista nueva | Despliegue de la copia (sembrador) | Dueño, con OK previo |
| 5 | Que la API exponga la marca de IVA | `xubio-api` (hoy no lo expone) | Propuesta, no bloqueante si se confía en el contrato |

**Punto 3, la clave de mapeo.** Hoy `PreciosXubio` busca por `producto_id` (entero). En la copia, el `producto_id` es el id simulado (`91001` a `91080`) y puede cambiar cuando se reemplace por datos reales. `xubio-api` recomienda mapear por **`codigo`** (`docs/SIMULACION-PRECIOS.md` §5: "conviene mapear por `codigo` de producto y no por `id`"). Propuesta: la correspondencia guarda el `codigo` (`BOLSA-001`…`BOLSA-080`) y `PreciosXubio` indexa por código. El `codigo` sale de la plantilla, por nombre, igual que en `generar_lista_precios` (retirado: el generador legacy se borró; la lista v2 sale de composicion/lista_intercambio.py).

## 5. Validaciones que propongo en la fuente `xubio`
- Moneda `ARS` (ya lo exige `_precios_de`).
- `iva` no nulo: si la alícuota no está definida, la lista no se usa (no se confía en precios no validados).
- Precio positivo; los productos sin ítem quedan sin precio (nunca 0).
- Timeout corto (2 s, ya en `ClienteXubioHttp`) y caché (`ttl` 300 s; error 30 s). La cotización **nunca** espera ni falla por esta consulta: si no responde, el valor queda null (SPEC 09).

## 6. Lo que debe hacer el dueño (y en qué orden)
1. Definir `alicuota` y `precios_incluyen_iva: false` (confirma lo de 20/11).
2. Decidir el costo y margen definitivos (archivo `PARAMETROS_COSTOS_RUTA`, fuera del repo).
3. Generar la lista con el costeador y cargar los 80 precios en `xubio-api` (commit con solo precios, `version` +1).
4. Validar con `python3 -m scripts.sembrar_simulacion --validar` (sin base ni credenciales).
5. Desplegar la copia (paso del sembrador en `docs/DESPLIEGUE-COPIA.md`). **Requiere OK previo del dueño.**
6. Activar en madypack: `MADYPACK_FUENTE_PRECIOS=xubio`, `XUBIO_API_URL` (loopback) y `XUBIO_API_TOKEN`. **Requiere OK previo del dueño.**

## 7. Riesgos
- El token viaja en la cabecera de una conexión a loopback; si `XUBIO_API_URL` apunta a otro host, la validación de arranque debe rechazarlo (solo https o loopback).
- Una lista parcial (algunos productos sin precio) deja esas bolsas sin valor: aceptable, pero debe verse en `/api/health` (combinaciones con valor).
- Cambiar de `producto_id` a `codigo` cambia `correspondencia_xubio.json` y `PreciosXubio`: hay que migrar también sus tests.
- La copia en el servidor puede no estar activa (dato de DevOps); ningún paso de este documento la toca.

## 8. Estado de la implementación (fuente `xubio`)
- Implementada en la composición: `MADYPACK_FUENTE_PRECIOS=xubio`, con `XUBIO_API_URL` y `XUBIO_API_TOKEN` juntas. Opcional: `XUBIO_API_TIMEOUT_SEG` (por defecto 2 s, entre 0,1 y 5).
- La correspondencia (`correspondencia_xubio.json`) se indexa por **`codigo`** (`BOLSA-001`…`BOLSA-080`) y apunta a la lista `9101` de la copia. El `producto_id` es informativo.
- `iva` null: la lista no se usa (no hay precios). Sin lista o con caída: el valor queda null y `/api/health` lo informa.
- Validación al arrancar: ambas variables presentes; URL https, o http solo a loopback; timeout en rango. Si no, la fuente cae a `sin_precios` con el motivo en el log. El token nunca se muestra.

## 9. Pasos finales de activación (orden)
Todo paso que toca un servidor requiere OK previo del dueño. Los valores reales de precios y de la lista los arma la sesión de xubio-api; este documento no los fija.

1. **Datos** (xubio-api): alícuota y `precios_incluyen_iva: false` en `lista.iva`, y los 80 precios cargados (`CARGADO`), validados con `python3 -m scripts.sembrar_simulacion --validar`.
2. **Copia desplegada** en el servidor de la copia, con el sembrador. Verificar en loopback, sin mostrar el token:
   `curl -sS -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $XUBIO_API_TOKEN" http://127.0.0.1:<puerto>/v1/listas-precio/9101`
   Esperado: `200`.
3. **Staging primero**: en el entorno de staging, `MADYPACK_FUENTE_PRECIOS=xubio`, `XUBIO_API_URL=http://127.0.0.1:<puerto>`, `XUBIO_API_TOKEN` (cargado por el dueño, nunca por chat). Reiniciar el servicio.
   Verificar: `curl -4 -sS http://127.0.0.1:<puerto_staging>/api/health` debe mostrar `precios.combinaciones_con_valor: 80` y `consulta: "ok"`. Enviar una cotización de prueba con datos ficticios: la respuesta trae `valor_estimado` entero, múltiplo de 100.
4. **Caída**: detener la copia (o apuntar a un puerto cerrado) y enviar una cotización de prueba: responde `ok:true`, la cotización se guarda sin valor, y `/api/health` muestra `consulta: "sin_respuesta"`. Volver a levantar la copia.
5. **Producción**: mismo orden, con `scripts/desplegar-produccion.sh`, después de staging y con OK del dueño. Verificar con `curl -4` a la portada y a `/api/health` (loopback) antes y después.
6. **Rollback**: quitar `MADYPACK_FUENTE_PRECIOS` (vuelve a `sin_precios`) y reiniciar. No requiere redespliegue. Verificar `precios.fuente: "sin_precios"`.

## 10. Lo que no cambia con esta fuente
- El envío de la cotización no espera a xubio-api más que el timeout (2 s) y nunca falla por ella (SPEC 09).
- Los precios son sin IVA (decisión del dueño, 20/11). El IVA no se suma en la cotización.
- Ninguna escritura va a Xubio: xubio-api en modo copia solo sirve lo cargado.
