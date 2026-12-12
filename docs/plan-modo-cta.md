# Plan: modo del CTA (directo / asistido) antes del chatbot

Estado: aprobado (#579). Sin código. No cambia lo que ve el público. Nombre de la variable actualizado a `IS_CTA_ASISTIDO` (épica #580) y, el 12/12/2026, a `ES_WHATSAPP` con significado invertido (ver `docs/cta-modo.md`).

**Contexto.** El dueño decidió que el chatbot reemplaza a WhatsApp como CTA principal. Hoy el modo
es un booleano (`IS_CTA_ASISTIDO` en su momento; hoy `ES_WHATSAPP`, ver `docs/cta-modo.md`). Se lee en
`infrastructure/config.py` y llega a `application/registrar_cotizacion.py` (exige necesidad, envía
el WhatsApp por correo), a `adapters/api/rutas.py` (monta o no «Escribinos») y a
`infrastructure/app.py` (composición).

## Opciones

**(a) Booleano «asistido / directo».** Es lo que ya hay. Cambio mínimo, sin migración. Pero
`asistido: bool` no admite un tercer modo (por ejemplo, chatbot como CTA principal): cada
`if asistido` habría que revisarlo otra vez.

**(b) Enum de modo de CTA: `directo` | `asistido`.** Se define en el dominio de `cotizaciones`
(`domain/modo_cta.py`, sin FastAPI, SQLite ni SMTP). La aplicación recibe el valor del enum y
nunca mira la variable de entorno. El adaptador de configuración traduce `ES_WHATSAPP=false|false`
al enum. Un tercer modo es agregar un valor y sus casos.

## Recomendación: (b)

1. **Dominio:** `ModoCta` (enum) y su regla pura (qué pide la consulta, si hay envío por correo).
2. **Aplicación:** `RegistrarCotizacion` y los casos de uso reciben `ModoCta`, no `bool`.
3. **Adaptadores e infraestructura:** `Ajustes` lee el booleano de siempre y lo mapea al enum.
   `rutas.py` y `app.py` usan el enum.

**Por qué no cambia el contrato del dueño:** la variable de entorno y el instalador siguen
siendo booleanos (nombres de entonces: `MADY_CTA_ASISTIDO`, `IS_CTA_ASISTIDO`; hoy `ES_WHATSAPP`). El enum vive solo dentro del código. No
hace falta una decisión nueva del dueño para este paso.

**Lo que sí queda para el dueño (nivel 3, después del chatbot):** cómo se configura un tercer modo.
Opciones: una variable nueva (`CTA_MODO`) que reemplace a la booleana, o mantener la booleana y
agregar otra. Se decide cuando haya un modo que configurar.

## Pasos propuestos (PRs chicos contra `develop`)

1. **Este plan** (docs). Sin código.
2. **Enum `ModoCta` en el dominio**, con tests de la traducción desde el booleano. Sin uso todavía.
3. **Aplicación y composición usan `ModoCta`**, con valor por defecto `directo`. El sitio no cambia:
   las pruebas existentes de `ES_WHATSAPP=true` y `true` siguen iguales.
4. **Quitar el booleano de la aplicación**, si queda algún uso.

Cada PR: `./scripts/ci.sh` en verde, menos de 400 líneas, sin tocar `frontend/` ni la portada. Los
textos y la portada esperan a ventas (#291) y a la política de privacidad (#255).

## Riesgos

- Mezclar la traducción con la lectura del entorno en el mismo PR: se evita en el paso 2.
- Un valor del enum sin caso en un `if`: los tests de cada modo cubren los dos valores.
