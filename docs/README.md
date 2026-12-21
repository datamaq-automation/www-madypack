# Índice de Documentación (`www-madypack`)

Documentación vigente del repositorio, organizada por tipo según la estructura canónica.

## Especificación del Sistema
* [srs-spec-www-madypack.md](srs-spec-www-madypack.md) — Especificación del sistema (SRS) y contrato general de arquitectura.

## Guías (`guias/`)
* [activacion-turnstile.md](guias/activacion-turnstile.md) — Orden de activación y configuración de Cloudflare Turnstile.
* [checklist-despliegue-manual-produccion.md](guias/checklist-despliegue-manual-produccion.md) — Lista de verificación paso a paso para despliegue manual en producción.
* [ci-local.md](guias/ci-local.md) — Ejecución y alcance del gate de CI local (`scripts/ci.sh`).
* [flujo-de-ramas.md](guias/flujo-de-ramas.md) — Flujo de ramas (`develop`, `main`) y reglas de merge.
* [frontend-lint.md](guias/frontend-lint.md) — Configuración y uso de ESLint y HTMLHint sobre el sitio estático.
* [plan-restauracion-devops.md](guias/plan-restauracion-devops.md) — Plan operativo de respaldo cifrado y restauración en VPS.
* [publicacion-reescritura.md](guias/publicacion-reescritura.md) — Procedimiento de limpieza de historial y verificación con gitleaks.
* [release-produccion.md](guias/release-produccion.md) — Procedimiento de empaquetado, release y promoción a producción.
* [verificacion-ciberdefensa.md](guias/verificacion-ciberdefensa.md) — Verificaciones de seguridad, cabeceras y CSP en el servidor.
* [verificacion-restauracion.md](guias/verificacion-restauracion.md) — Comprobación de integridad y descifrado de respaldos `.db.age`.

## Referencia (`referencia/`)
* [arquitectura-ddd.md](referencia/arquitectura-ddd.md) — Bounded contexts y reglas DDD del backend.
* [contrato-api.md](referencia/contrato-api.md) — Contrato del formulario público, endpoints y supuestos pendientes.
* [costo-completo.md](referencia/costo-completo.md) — Definición de costo completo, margen y flujo de precios.
* [estructura-objetivo.md](referencia/estructura-objetivo.md) — Estructura objetivo de 4 círculos verificada por `test_estructura.py`.
* [medicion-gtm.md](referencia/medicion-gtm.md) — Especificación del bloque `MP_MEDICION` (GA4 y Meta Pixel).
* [medidas-catalogo.md](referencia/medidas-catalogo.md) — Tabla de medidas del catálogo y correspondencia real en milímetros.
* [parametros-costos.md](referencia/parametros-costos.md) — Esquema y permisos del archivo YAML externo de parámetros de costos.
* [retencion-plazos.md](referencia/retencion-plazos.md) — Plazos de retención, purga automática y anonimización de datos.
* [sku-y-gramaje.md](referencia/sku-y-gramaje.md) — Reglas de codificación SKU, gramajes y variantes de intercambio.
* [uso-de-xubio-en-madypack.md](referencia/uso-de-xubio-en-madypack.md) — Alcance de integración, puertos y bandeja de salida hacia Xubio.

## Especificaciones de Features (`specs/`)
* [SPEC-16-verificacion-de-correo.md](specs/SPEC-16-verificacion-de-correo.md) — Especificación de verificación y entrega de correo.
* [SPEC-20-canales-asistente-y-correo.md](specs/SPEC-20-canales-asistente-y-correo.md) — Especificación de canales del asistente y correo.

## Pendientes de Clasificación (Lote PR 1B)
* [asistente-chatwoot-webhook.md](asistente-chatwoot-webhook.md) — Diseño e integración del webhook y bot de Chatwoot.
* [auditoria-dependencias-secretos-2026-11-30.md](auditoria-dependencias-secretos-2026-11-30.md) — Auditoría de dependencias y secretos.
* [composicion.md](composicion.md) — Cableado de dependencias y composición de casos de uso.
* [contenido-portada.md](contenido-portada.md) — Estructura editorial de la portada del sitio.
* [cotizaciones-sinteticas.md](cotizaciones-sinteticas.md) — Generación de cotizaciones sintéticas para pruebas.
* [csp-report-only-borrador.md](csp-report-only-borrador.md) — Borrador de política CSP en modo informe.
* [cta-modo.md](cta-modo.md) — Modos del llamado a la acción (`original` y `filtro`).
* [destinos-correo-por-entorno.md](destinos-correo-por-entorno.md) — Destinos de correo configurados por entorno.
* [diagnostico-plantillas-catalogo-css.md](diagnostico-plantillas-catalogo-css.md) — Diagnóstico previo de plantillas, catálogo y CSS.
* [estado-respaldo.md](estado-respaldo.md) — Formato y publicación del estado de respaldos.
* [export-cotizaciones.md](export-cotizaciones.md) — Exportación diaria de cotizaciones.
* [importador-produccion.md](importador-produccion.md) — Especificación del importador de planilla de producción.
* [informe-evidencia.md](informe-evidencia.md) — Generación del informe de evidencia operativa.
* [inventario-responsabilidades.md](inventario-responsabilidades.md) — Inventario de responsabilidades por módulo.
* [no-conformidades.md](no-conformidades.md) — Registro y tratamiento de no conformidades.
* [paginas.md](paginas.md) — Declaración y publicación de páginas internas.
* [precios-costeo-activacion.md](precios-costeo-activacion.md) — Activación operativa del flujo de precios y costeo.
* [precios-via-xubio-api.md](precios-via-xubio-api.md) — Sincronización de listas de precios vía API de Xubio.
* [primera-lista-de-precios.md](primera-lista-de-precios.md) — Proceso de carga de la primera lista de precios.
* [proceso-productivo.md](proceso-productivo.md) — Descripción del proceso productivo y rutas (`R1`–`R7`).
* [redirecciones.md](redirecciones.md) — Reglas de redirección HTTP del sitio.
* [seguimiento-comercial.md](seguimiento-comercial.md) — Estados y flujo de seguimiento comercial.
* [supresion-a-pedido.md](supresion-a-pedido.md) — Procedimiento de supresión de datos a pedido.

## Otros Recursos y Subcarpetas
* [docencia/cronograma-y-rubricas.md](docencia/cronograma-y-rubricas.md) — Cronograma y rúbricas de docencia.
* [docencia/guias-tp.md](docencia/guias-tp.md) — Guías de trabajos prácticos.
* [widget-chatwoot/DISENO.md](widget-chatwoot/DISENO.md) — Diseño del widget personalizado de Chatwoot.
* [widget-chatwoot/montaje.js](widget-chatwoot/montaje.js) — Script de montaje del widget de Chatwoot.
* [canales-ejemplos.json](canales-ejemplos.json) — Ejemplos de payload por canal de entrada.
* [costeo-parametros-ejemplo.json](costeo-parametros-ejemplo.json) — Ejemplo JSON de parámetros de costeo.
* [parametros-costos.ejemplo.yaml](parametros-costos.ejemplo.yaml) — Plantilla YAML de parámetros de costos.
