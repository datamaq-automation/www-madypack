# SPEC 16: verificación del correo del cliente (variante intermedia)

Estado: **propuesta, pendiente de implementación.** Decisión del dueño (opción B, variante
intermedia): la cotización llega a contacto@madypack.com.ar al instante, marcada como
«correo no verificado», y el enlace de verificación va en el correo de confirmación al cliente.

## 1. Objetivo

- MadyPack no pierde ninguna consulta: el mail a ventas sale al instante, como hoy.
- Ventas ve si el correo del cliente fue verificado, para priorizar y para no escribir a una
  dirección inventada.
- El cliente confirma que el correo es suyo haciendo clic en un enlace de 48 h.

No cambia: la validación, el honeypot, el límite por IP, la idempotencia, el orden de envío
(primero a MadyPack, después al cliente) ni el tope de confirmaciones por dirección y día.

## 2. Flujo

1. `POST /api/cotizaciones` valida y guarda la cotización con `verificacion_estado = 'pendiente'`.
   Genera un token de verificación y guarda **solo su hash** y el vencimiento (creación + 48 h).
2. Mail a MadyPack (sin cambios de envío): incluye la marca **«Correo no verificado»** y el
   texto «Se envió un enlace de verificación al cliente». **No incluye el token.**
3. Mail de confirmación al cliente (`mensaje_confirmacion`): incluye el enlace
   `https://madypack.com.ar/verificar?t=<token>` y dice que vence en 48 h.
4. El cliente hace clic en `GET /verificar?t=<token>`:
   - token válido, sin usar y no vencido → `verificacion_estado = 'verificada'`, se guarda
     `verificada_en`, y la página muestra «Gracias, confirmamos tu correo».
   - vencido → página «El enlace venció»; la cotización queda como estaba.
   - ya usado → página «Este enlace ya se usó»; no cambia nada.
   - inexistente o malformado → 404 con la misma página genérica (no revela si el token existió).
5. Ventas no recibe un segundo mail al verificar (ver §6, pregunta abierta).

### Reintentos e idempotencia
- Una misma clave de idempotencia (o la misma huella dentro de la ventana) **no crea un token
  nuevo**: devuelve la cotización existente.
- Si falla el mail de confirmación, el reenvío (`reenviar_pendientes`) **rota el token**: genera
  uno nuevo, guarda su hash y reemplaza el anterior. El token original deja de servir.
- El tope de confirmaciones por dirección y día (`confirmacion_permitida`) sigue vigente.

## 3. Estados

Estado nuevo, separado de los existentes:

| Campo | Valores | Quién lo escribe |
|---|---|---|
| `verificacion_estado` | `pendiente` (default), `verificada`, `no_aplica` | registro (`pendiente` o `no_aplica` si `MAIL_CONFIRMACION=false`), verificación |
| `verificacion_vence_en` | timestamp UTC (creación + 48 h) | registro, rotación en reenvío |
| `verificada_en` | timestamp UTC o NULL | verificación |
| `verificacion_token_hash` | SHA-256 hex del token, o NULL | registro, rotación en reenvío, verificación (se borra al verificar) |

«Vencida» no se guarda: se deriva (`pendiente` y `ahora > verificacion_vence_en`).

`estado_confirmacion` (la confirmación al cliente) y `estado_mail` (el mail a ventas) **no
cambian de significado**. `verificacion_estado` es independiente de ambos.

## 4. Token

- Generación: `secrets.token_urlsafe(32)` (256 bits). Nunca `random`.
- Almacenamiento: solo `sha256(token)`. El token en claro existe solo en el mail al cliente.
- Un solo uso: la verificación es un `UPDATE ... WHERE verificacion_token_hash = ? AND
  verificacion_estado = 'pendiente' AND verificacion_vence_en > ?` atómico. Al verificar, se
  borra el hash. Dos clics simultáneos: solo uno cambia la fila.
- Vencimiento: 48 h desde la creación o la última rotación. El límite es inclusivo en el
  vencimiento (`ahora > vence_en` ⇒ vencido).
- Comparación: por igualdad del hash en la base (el hash ya oculta el token); no comparar el
  token en claro.
- Logs: el token **nunca** se loguea, ni en el enlace de la página, ni en el `Referer` (la página
  de verificación no carga recursos externos).

## 5. Qué ve ventas

- Mail a MadyPack: asunto y cuerpo igual que hoy, con la línea «Correo no verificado».
- CSV (§7 de `docs/referencia/contrato-api.md`): columnas nuevas `Correo verificado` (Sí/No) y
  `Verificado el`. Se llenan al exportar, no en el mail.
- Ventas no puede verificar a nadie desde el mail: no hay enlace de verificación allí.

## 6. Preguntas abiertas (del dueño, no decididas aquí)

1. ¿Ventas recibe un segundo mail cuando el cliente verifica? Propuesta técnica: no (ver CSV).
2. ¿Qué pasa con una cotización vencida sin verificar? Propuesta técnica: queda en la base hasta
   el borrado por retención (`RETENCION_COTIZACIONES_MESES`) y no se reenvía sola.
3. ¿El cliente puede pedir un enlace nuevo desde la web? Propuesta técnica: no en esta versión;
   ventas puede reenviar la confirmación con `reenviar_pendientes`.
4. Cotizaciones anteriores a esta versión: `verificacion_estado = 'no_aplica'` en la migración.

## 7. Tests

Dominio (`tests/unit/domain/`):
- el token tiene 256 bits (43 caracteres urlsafe) y dos generaciones no coinciden;
- el hash es SHA-256 y el token en claro no aparece en la estructura guardada;
- vencimiento: `ahora == vence_en` vigente; `ahora > vence_en` vencido.

Aplicación (`tests/unit/application/test_verificacion.py`, con fakes):
- el registro guarda hash y vencimiento, nunca el token;
- el mail a MadyPack contiene «Correo no verificado» y no contiene el token;
- el mail de confirmación contiene el enlace con el token;
- repetir la misma clave no crea un token nuevo;
- el reenvío rota el token: el anterior ya no verifica;
- verificar con token válido → `verificada`;
- verificar dos veces → la segunda no cambia nada;
- verificar con token vencido → no cambia;
- token inexistente → no cambia.

Persistencia (`tests/integration/adapters/`):
- la migración agrega columnas y deja `no_aplica` en las filas anteriores;
- el `CHECK` rechaza estados fuera de la lista;
- la verificación concurrente (dos conexiones) marca una sola vez.

API (`tests/integration/api/test_verificacion.py`):
- `GET /verificar?t=<válido>` → 200 y la página de éxito;
- vencido → página de vencido; usado → página de usado;
- inexistente o malformado → 404 con la página genérica;
- la respuesta no contiene el hash ni el token.

Retención (`tests/integration/infrastructure/test_retencion.py`):
- una cotización no verificada se borra con la misma regla de retención que las demás.

E2E (`tests/frontend/test_verificacion.py`): alta → mail a ventas sin token → confirmación con
enlace → clic → `verificada` en el CSV.

## 8. Plan de PRs apilados (cada uno < 400 líneas entre código y tests)

Base de cada PR: el anterior, hasta que el primero entre a `develop`. Antes de mergear un
PR apilado, se mueve el siguiente a `develop` (regla de CLAUDE.md).

| PR | Contenido | Líneas aprox. |
|---|---|---|
| 1 | Esquema y migración (columnas, `CHECK`, `no_aplica` en filas viejas), `domain/verificacion.py` (token, hash, vencimiento) y sus tests | ~250 |
| 2 | Aplicación: registro guarda hash y vencimiento; mail a ventas con la marca; mail de confirmación con enlace; idempotencia; rotación en `reenviar_pendientes`; tests de aplicación y persistencia | ~350 |
| 3 | Caso de uso `verificar_correo`, ruta `GET /verificar`, páginas de resultado y sus tests (incluido el de dos clics) | ~320 |
| 4 | Exportación CSV (columnas nuevas), retención sobre no verificadas, `docs/referencia/contrato-api.md` §6.2 y §7, test e2e | ~250 |

Ninguno supera 400 líneas. Si el PR 2 se pasa, se parte en 2a (registro) y 2b (reenvío).

## 9. Qué tiene que pasar primero con el repo

Antes de implementar el PR 1:
1. `backend/src/domain/cotizaciones/cotizacion.py` está vacío en el worktree. El índice tiene la
   versión completa (blob `f03a00d`, 5411 bytes). Restaurarlo con `git checkout -- <ruta>` es
   lo que lo devuelve, pero **no debe hacerse mientras la otra sesión (`2117bbc4`) tenga cambios
   en curso en el árbol** (~235 cambios). Lo decide el dueño.
2. El árbol de trabajo tiene ~235 cambios sin commitear de varias ramas. Hace falta que cada
   trabajo quede en su rama (commit o stash) antes de crear la rama del PR 1.
3. Crear la rama `feat/verificacion-correo` desde `develop` (no desde `ci/pr-todas-las-bases`).
4. Con (1) resuelto, `pytest` debería correr. Hoy falla en colección por ese archivo vacío.
5. El venv `backend/.venv` ya está armado con `requirements-dev.txt`.

Esta spec no se implementa todavía. Pendiente de OK de la orquestadora.
