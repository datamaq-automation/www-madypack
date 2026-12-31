# Supresión de datos a pedido (procedimiento interno)

Borrador técnico para ISO 27001 (A.5.34, A.8.10; opción A, alinearse sin certificar). **No es asesoramiento legal ni texto público**:
el plazo de respuesta y la redacción en la política de privacidad los decide el dueño con revisión legal (#19).

## Cuándo se usa
Una persona escribe a atencionalcliente@madypack.com.ar y pide eliminar sus datos (Ley 25.326). Antes de borrar, confirmar que
quien pide es la persona titular del e-mail (responder a esa casilla). El pedido se responde en cinco días hábiles (decisión del
dueño del 29/12/2026; el plazo lo confirma la revisión legal).

## Qué se guarda del pedido
Decisión del dueño del 29/12/2026. Sirve solo para repetir el borrado si se restaura una copia de seguridad.

- **Qué:** una línea por pedido, con el contacto (el e-mail o, si no dejó, el celular), la fecha del pedido y la fecha del
  borrado. Nada más: ni nombre, ni motivo, ni el texto del correo.
- **Dónde:** en un archivo privado. No va en este repo ni en la base. Una copia cifrada se suma a las copias externas, para poder
  recuperarlo si se pierde el original.
- **Quién anota:** quien administra los sistemas, que es quien ejecuta el borrado. El contacto y la fecha del pedido, antes de
  borrar; la fecha del borrado, al terminar el paso 4.
- **Cuándo se borra cada línea:** sola, a los 40 días de la fecha del borrado, porque las copias duran hasta unos 35. Como el
  archivo también se copia, el contacto termina de desaparecer a los 76 días, aproximadamente. Una vez por semana se comprueba
  que siga funcionando.
- **El correo del pedido no se conserva:** se borra al final (paso 6).

## Pasos (los ejecuta DevOps o el dueño; este repo no toca el servidor)
Antes de empezar, anotar el contacto y la fecha del pedido («Qué se guarda del pedido»).

Para que el e-mail no quede en el historial de la terminal, no escribirlo en el comando: cargarlo con
`read -r -p 'E-mail: ' CORREO` y usar `--email "$CORREO"`. Al terminar, `unset CORREO`. Lo mismo vale para el celular.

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
   - Borrar de las casillas de MadyPack (contacto@ y atencionalcliente@) los correos de esa persona, salvo el del pedido de
     baja, que hace falta para responderle (paso 5).
   - Si consultó por el formulario de un anuncio de Google, borrar las copias descargadas de esa consulta: planillas y
     archivos reenviados.
   - Los respaldos ya tomados conservan la fila hasta que vencen. No se reescriben; si la persona lo exige, decisión del dueño.
     - En el servidor: las últimas 14 copias diarias (`deploy/madypack-respaldo.service`, `--conservar 14`).
     - En Cloudflare R2: copias cifradas que se borran solas a los 35 días, aproximadamente. Durante los primeros 30 están
       bloqueadas y nadie las puede borrar, tampoco a pedido.
   - Las copias automáticas que salen del servidor se borran solas, a los 35 días como máximo. Una copia sacada a mano no se
     borra sola: revisarla aparte.
   - Los exportes diarios no tienen datos personales: no hay nada que borrar.
   - Anotar la fecha del borrado en el archivo privado.
5. Responder a la persona confirmando la baja y la salvedad de los respaldos: sus datos pueden seguir en las copias de
   seguridad del servidor (hasta 14 días) y en las copias cifradas que se guardan fuera de él (hasta unos 35 días). Se borran
   solas. Avisarle también que guardamos 40 días su
   contacto y las fechas del pedido y del borrado, solo para repetirlo si se restaura una copia, y que ese registro también
   queda en las copias cifradas: en total, unos 76 días.
   Si consultó por el formulario de un anuncio, avisarle también que Google conserva su propia copia, que no controlamos.
6. Borrar el correo del pedido y nuestra respuesta: de la bandeja de entrada, de enviados y de la papelera.

## Si se restaura una copia: repetir los borrados
Una copia anterior a un borrado trae de vuelta los datos. Hay que borrarlos otra vez **antes** de volver a arrancar el servicio
y las copias diarias (`deploy/corte-y-respaldos.md`, «Restaurar»); si no, una copia nueva los guardaría de nuevo.
1. Anotar la fecha de la copia restaurada. Si el archivo privado también se perdió, recuperarlo antes de la copia externa más
   nueva y borrar primero las líneas que ya vencieron.
2. En el archivo privado, buscar las líneas con fecha de borrado igual o posterior a la de la copia. También las que todavía no
   tienen fecha de borrado: ese pedido quedó a medias.
3. Para cada una, repetir los pasos 1 y 3 (simular y `--confirmar`) sobre la base restaurada.
4. Si se restauró Chatwoot, volver a borrar ahí el contacto y sus conversaciones. Si se restauró una casilla, volver a borrar los
   correos de la persona, incluido el del pedido.
5. Comparar la cantidad de líneas con las filas de `supresiones` de la base que se apartó, desde la fecha de la copia. Esa tabla
   guarda fecha y cantidades, sin e-mail. Si no coinciden, o si el archivo no se puede leer, no arrancar el servicio y avisar
   al dueño.
6. Las líneas no cambian: conservan su fecha y se borran cuando les toca.

- **Si el archivo se perdió y tampoco se puede recuperar:** restaurar la copia más reciente que sirva. Ya tiene aplicados los
  borrados anteriores a ella: solo pueden volver los datos de quienes se dieron de baja después. Avisar al dueño antes de
  arrancar.
- **Copias de 40 días o más:** no restaurarlas sin consultar al dueño. Las líneas de esos borrados ya no existen.
- **Conversaciones del asistente:** el archivo no guarda su número, y la base no las vincula con un e-mail. Si la copia trae una que
  se había borrado, hay que buscarla en Chatwoot; si ahí ya no está, no se puede identificar. Resolverlo antes de prender el
  asistente.

## Qué no hace
- No imprime el e-mail ni otros datos: la salida son conteos y números de conversación.
- No borra los mensajes no entendidos del asistente (`asistente_no_entendidos`): se guardan enmascarados y sin id, así que no se
  pueden atribuir a una persona. Vencen a los 12 meses.
- No borra en Google, Meta ni Cloudflare: esos datos los tratan ellos según sus políticas.

## Rollback
No hay rollback de un borrado. Una cotización borrada por error solo se recupera de un respaldo previo (contradice el pedido de la persona; caso por caso).
