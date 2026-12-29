# Supresión de datos a pedido (procedimiento interno)

Borrador técnico para ISO 27001 (A.5.34, A.8.10; opción A, alinearse sin certificar). **No es asesoramiento legal ni texto público**:
el plazo de respuesta y la redacción en la política de privacidad los decide el dueño con revisión legal (#19).

## Cuándo se usa
Una persona escribe a atencionalcliente@madypack.com.ar y pide eliminar sus datos (Ley 25.326). Antes de borrar, confirmar que
quien pide es la persona titular del e-mail (responder a esa casilla). No guardar el pedido con datos de más.

## Pasos (los ejecuta DevOps o el dueño; este repo no toca el servidor)
1. Simular: `python -m src.infrastructure.cli.suprimir --email <correo>`. Es lo que hace por defecto: no toca nada. Informa cuántas
   cotizaciones y filas del asistente se borrarían, qué conversaciones de Chatwoot están vinculadas y cuántos respaldos existen.
   - En Chatwoot, buscar el e-mail y anotar el número de cada conversación de esa persona. La base no vincula una conversación del
     asistente con un e-mail: cada número se agrega al comando con `--conversacion <número>` (se puede repetir).
   - Si la persona no dejó e-mail (una consulta de un anuncio puede no traerlo), buscarla por celular: `--celular <número>`. Solo
     muestra los números de cotización; después de comprobar que son suyas, se borran con `--cotizacion <número>` (se puede repetir).
     El número también está en el correo que recibió ventas.
   - Si el comando dice que otras cotizaciones «pueden ser de la misma persona», revisarlas igual: no las borra solo.
2. Respaldo previo verificado de la base (`systemctl start madypack-respaldo.service`).
3. Borrar: el mismo comando con `--confirmar`. Borra con `secure_delete`, trunca el `-wal` y deja una fila en `supresiones` (fecha y cantidades, sin e-mail).
4. A mano, fuera del comando:
   - En Chatwoot, borrar el contacto y sus conversaciones. Va después del paso 3: el comando no llama a Chatwoot, solo lo avisa.
   - Borrar de las casillas de MadyPack (contacto@ y atencionalcliente@) los correos de esa persona.
   - Los respaldos ya tomados conservan la fila hasta que vencen. No se reescriben; si la persona lo exige, decisión del dueño.
     - En el servidor: las últimas 14 copias diarias (`deploy/madypack-respaldo.service`, `--conservar 14`).
     - En Cloudflare R2: copias cifradas que se borran solas a los 35 días, aproximadamente. Durante los primeros 30 están
       bloqueadas y nadie las puede borrar, tampoco a pedido.
   - Las copias que se sacaron del servidor (descargas a otros equipos) no tienen un borrado automático: revisarlas aparte.
   - Los exportes diarios no tienen datos personales: no hay nada que borrar.
5. Responder a la persona confirmando la baja y la salvedad de los respaldos: sus datos pueden seguir en las copias de
   seguridad del servidor (hasta 14 días) y en las copias cifradas que guarda Cloudflare (unos 35 días). Se borran solas.

## Si se restaura una copia
Una copia anterior a una supresión trae de vuelta los datos borrados. Hay que eliminarlos otra vez **antes** de volver a
arrancar el servicio (`deploy/corte-y-respaldos.md`, «Restaurar»):
1. Anotar la fecha de la copia y listar las supresiones posteriores. Están en la tabla `supresiones` de la base que se
   apartó, no en la copia. Si esa base no se puede leer, valen los pedidos de baja recibidos desde esa fecha.
2. Identificar a cada persona por su pedido de baja: `supresiones` guarda solo fecha y cantidades, sin e-mail.
3. Repetir para cada una los pasos 1 y 3 de arriba (simular y `--confirmar`) sobre la base restaurada.
4. Si se restauró Chatwoot, volver a borrar ahí el contacto y sus conversaciones.

**Pendiente de decisión del dueño:** dónde y por cuánto tiempo se guarda el pedido de baja. Si se borra junto con los demás
correos de la persona (paso 4), después no hay cómo saber a quién volver a eliminar.

## Qué no hace
- No imprime el e-mail ni otros datos: la salida son conteos y números de conversación.
- No borra los mensajes no entendidos del asistente (`asistente_no_entendidos`): se guardan enmascarados y sin id, así que no se
  pueden atribuir a una persona. Vencen a los 12 meses.
- No borra en Google, Meta ni Cloudflare: esos datos los tratan ellos según sus políticas.

## Rollback
No hay rollback de un borrado. Una cotización borrada por error solo se recupera de un respaldo previo (contradice el pedido de la persona; caso por caso).
