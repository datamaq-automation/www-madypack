# Widget de Chatwoot en el sitio (diseño, épica #580)

Estado: diseño preparado. No está aplicado al sitio: falta la autorización de frontend del dueño
(su `touch` en la terminal) y la etiqueta de frontend en el PR, que solo pone el dueño.

## Qué ve el público, según el modo
- **Directo (por defecto):** nada del widget. `GET /api/configuracion` devuelve `{"widget": null}`
  y el montaje no hace nada. WhatsApp sigue visible.
- **Asistido con URL y token:** el backend devuelve `{"widget": {"url": ...}}`. El sitio carga
  `<url>/packs/js/sdk.js` y llama `chatwootSDK.run({ websiteToken, baseUrl })`.
- **Asistido sin URL o sin token:** no se monta; el backend ya dejó el aviso en el log.

## Dónde vive cada dato
- `CHATWOOT_URL`: el backend la publica en `/api/configuracion` (PR #582, ya en develop).
- `CHATWOOT_TOKEN`: no sale por la API. El instalador lo escribiría en la configuración del
  formulario, con una plantilla `__CHATWOOT_TOKEN__`, igual que el modo del CTA. Es un token de
  sitio de Chatwoot, que va en la página por diseño; el dueño decide si se publica en staging y
  en producción.
- Montaje: `docs/referencia/widget-chatwoot-montaje.js` (`debeMontar`, `scriptDelSdk`). Al aplicarlo se copia
  al árbol del sitio y se llama después del consentimiento.

## Textos
Los textos del widget y de la portada quedan marcados como «pendiente de ventas (#291)». No se
publican como definitivos.

## Para aplicarlo (después)
1. El dueño crea la autorización de frontend en su terminal.
2. Se copia `montaje.js`, se agrega la carga en la portada y la plantilla del token.
3. La etiqueta de frontend la pone solo el dueño en el PR.
