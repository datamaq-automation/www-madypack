# Seguimiento comercial de las cotizaciones

Borrador técnico para ISO 9001 (8.2 requisitos del cliente, 9.1.2 satisfacción y seguimiento). Es interno: no cambia nada que vea el público ni promete plazos.

## Estados
`nueva` → `contactada` → `cotizada` → `ganada` o `perdida`. Toda cotización nace `nueva`; el aviso por mail (`estado_mail`) es otra cosa y sigue igual. Se puede pasar de cualquier estado a cualquier otro (una perdida puede reabrirse).

## Comandos (los ejecuta quien atiende; en el servidor, con OK del dueño)
```
python -m src.infrastructure.cli.estado_comercial listar                       # conteo por estado
python -m src.infrastructure.cli.estado_comercial listar --email <correo>      # id, fecha y estado de esa persona
python -m src.infrastructure.cli.estado_comercial marcar --id N --estado contactada [--simular]
```
El id de la cotización se obtiene con `listar --email`. La salida no incluye nombre ni otros datos.

## Primera respuesta
La primera vez que una cotización sale de `nueva` se guarda `primera_respuesta_en` (el instante del cambio). No se vuelve a tocar, ni siquiera si la cotización vuelve a `nueva`. De ahí sale el tiempo de primera respuesta (fecha de la cotización → `primera_respuesta_en`) que T4 agrega al export.

## Migración y rollback
Las columnas `estado_comercial` (DEFAULT `nueva`) y `primera_respuesta_en` se agregan solas al abrir la base (PR de esquema). Las filas existentes quedan `nueva`. Rollback: publicar la versión anterior, que ignora las dos columnas; no hace falta quitarlas (`DROP COLUMN` necesita SQLite 3.35 y la versión mínima admitida es la 3.26).

## Limitaciones
El estado se actualiza a mano: si nadie lo marca, el indicador de «sin responder» (T4) cuenta esa cotización como pendiente. Falta decidir quién marca y cuándo (decisión de la empresa, no técnica).
