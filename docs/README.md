# Índice de Documentación (`www-madypack`)

Documentación vigente del repositorio, organizada por tipo según la estructura canónica.

## Especificación del Sistema
* [srs-spec-www-madypack.md](srs-spec-www-madypack.md) — Especificación del sistema (SRS) y contrato general de arquitectura.

## Guías (`guias/`)
* [activacion-turnstile.md](guias/activacion-turnstile.md) — Orden de activación y configuración de Cloudflare Turnstile.
* [checklist-despliegue-manual-produccion.md](guias/checklist-despliegue-manual-produccion.md) — Lista de verificación paso a paso para despliegue manual en producción.
* [ci-local.md](guias/ci-local.md) — Ejecución y alcance del gate de CI local (`scripts/ci.sh`).
* [docencia-cronograma-y-rubricas.md](guias/docencia-cronograma-y-rubricas.md) — Cronograma y rúbricas de docencia.
* [docencia-guias-tp.md](guias/docencia-guias-tp.md) — Guías de trabajos prácticos.
* [docencia-imagenes-guias-tp.md](guias/docencia-imagenes-guias-tp.md) — Guías de trabajos prácticos del Módulo 18 (Procesamiento Digital de Imágenes).
* [docencia-ml-guias-tp.md](guias/docencia-ml-guias-tp.md) — Guías de trabajos prácticos del Módulo 12 (Aprendizaje Automático).
* [docencia-pp-modelizado-ia.md](guias/docencia-pp-modelizado-ia.md) — Guía de Práctica Profesionalizante del Módulo 19 (Modelizado de Sistemas de IA).
* [docencia-pp-proyecto-integrador.md](guias/docencia-pp-proyecto-integrador.md) — Guía de Práctica Profesionalizante del Módulo 20 (Proyecto Integrador).
* [docencia-seminario-caso.md](guias/docencia-seminario-caso.md) — Estudio de caso del Módulo 17 (Seminario de actualización).
* [flujo-de-ramas.md](guias/flujo-de-ramas.md) — Flujo de ramas (`develop`, `main`) y reglas de merge.
* [frontend-lint.md](guias/frontend-lint.md) — Configuración y uso de ESLint y HTMLHint sobre el sitio estático.
* [plan-restauracion-devops.md](guias/plan-restauracion-devops.md) — Plan operativo de respaldo cifrado y restauración en VPS.
* [precios-costeo-activacion.md](guias/precios-costeo-activacion.md) — Activación operativa del flujo de precios y costeo.
* [primera-lista-de-precios.md](guias/primera-lista-de-precios.md) — Proceso de carga de la primera lista de precios.
* [publicacion-reescritura.md](guias/publicacion-reescritura.md) — Procedimiento de limpieza de historial y verificación con gitleaks.
* [release-produccion.md](guias/release-produccion.md) — Procedimiento de empaquetado, release y promoción a producción.
* [supresion-a-pedido.md](guias/supresion-a-pedido.md) — Procedimiento de supresión de datos a pedido.
* [verificacion-ciberdefensa.md](guias/verificacion-ciberdefensa.md) — Verificaciones de seguridad, cabeceras y CSP en el servidor.
* [verificacion-restauracion.md](guias/verificacion-restauracion.md) — Comprobación de integridad y descifrado de respaldos `.db.age`.

## Referencia (`referencia/`)
* [aviso-minimo.md](referencia/aviso-minimo.md) — Aviso por Telegram solo si algo falla en el servidor.
* [arquitectura-ddd.md](referencia/arquitectura-ddd.md) — Bounded contexts y reglas DDD del backend.
* [asistente-chatwoot-webhook.md](referencia/asistente-chatwoot-webhook.md) — Diseño e integración del webhook y bot de Chatwoot.
* [auditoria-srs-spec.md](referencia/auditoria-srs-spec.md) — Auditoría técnica contra `srs-spec-backend-fastapi.md` y backlog de brechas.
* [auditoria-dependencias-secretos-2026-11-30.md](referencia/auditoria-dependencias-secretos-2026-11-30.md) — Auditoría de dependencias y secretos.
* [canales-ejemplos.json](referencia/canales-ejemplos.json) — Ejemplos de payload por canal de entrada.
* [composicion.md](referencia/composicion.md) — Cableado de dependencias y composición de casos de uso.
* [contenido-portada.md](referencia/contenido-portada.md) — Estructura editorial de la portada del sitio.
* [contrato-api.md](referencia/contrato-api.md) — Contrato del formulario público, endpoints y supuestos pendientes.
* [costeo-parametros-ejemplo.json](referencia/costeo-parametros-ejemplo.json) — Ejemplo JSON de parámetros de costeo.
* [costo-completo.md](referencia/costo-completo.md) — Definición de costo completo, margen y flujo de precios.
* [cotizaciones-sinteticas.md](referencia/cotizaciones-sinteticas.md) — Generación de cotizaciones sintéticas para pruebas.
* [csp-report-only-borrador.md](referencia/csp-report-only-borrador.md) — Borrador de política CSP en modo informe.
* [cta-modo.md](referencia/cta-modo.md) — Modos del llamado a la acción (`original` y `filtro`).
* [destinos-correo-por-entorno.md](referencia/destinos-correo-por-entorno.md) — Destinos de correo configurados por entorno.
* [diagnostico-plantillas-catalogo-css.md](referencia/diagnostico-plantillas-catalogo-css.md) — Diagnóstico previo de plantillas, catálogo y CSS.
* [estado-respaldo.md](referencia/estado-respaldo.md) — Formato y publicación del estado de respaldos.
* [estructura-objetivo.md](referencia/estructura-objetivo.md) — Estructura objetivo de 4 círculos verificada por `test_estructura.py`.
* [export-cotizaciones.md](referencia/export-cotizaciones.md) — Exportación diaria de cotizaciones.
* [importador-produccion.md](referencia/importador-produccion.md) — Especificación del importador de planilla de producción.
* [informe-evidencia.md](referencia/informe-evidencia.md) — Generación del informe de evidencia operativa.
* [inventario-responsabilidades.md](referencia/inventario-responsabilidades.md) — Inventario de responsabilidades por módulo.
* [medicion-gtm.md](referencia/medicion-gtm.md) — Especificación del bloque `MP_MEDICION` (GA4 y Meta Pixel).
* [medidas-catalogo.md](referencia/medidas-catalogo.md) — Tabla de medidas del catálogo y correspondencia real en milímetros.
* [no-conformidades.md](referencia/no-conformidades.md) — Registro y tratamiento de no conformidades.
* [paginas.md](referencia/paginas.md) — Declaración y publicación de páginas internas.
* [parametros-costos.ejemplo.yaml](referencia/parametros-costos.ejemplo.yaml) — Plantilla YAML de parámetros de costos.
* [parametros-costos.md](referencia/parametros-costos.md) — Esquema y permisos del archivo YAML externo de parámetros de costos.
* [precios-via-xubio-api.md](referencia/precios-via-xubio-api.md) — Sincronización de listas de precios vía API de Xubio.
* [proceso-productivo.md](referencia/proceso-productivo.md) — Descripción del proceso productivo y rutas (`R1`–`R7`).
* [redirecciones.md](referencia/redirecciones.md) — Reglas de redirección HTTP del sitio.
* [retencion-plazos.md](referencia/retencion-plazos.md) — Plazos de retención, purga automática y anonimización de datos.
* [seguimiento-comercial.md](referencia/seguimiento-comercial.md) — Estados y flujo de seguimiento comercial.
* [sku-y-gramaje.md](referencia/sku-y-gramaje.md) — Reglas de codificación SKU, gramajes y variantes de intercambio.
* [uso-de-xubio-en-madypack.md](referencia/uso-de-xubio-en-madypack.md) — Alcance de integración, puertos y bandeja de salida hacia Xubio.
* [widget-chatwoot-diseno.md](referencia/widget-chatwoot-diseno.md) — Diseño del widget personalizado de Chatwoot.
* [widget-chatwoot-montaje.js](referencia/widget-chatwoot-montaje.js) — Script de montaje del widget de Chatwoot.

## Especificaciones de Features (`specs/`)
* [SPEC-16-verificacion-de-correo.md](specs/SPEC-16-verificacion-de-correo.md) — Especificación de verificación y entrega de correo.
* [SPEC-20-canales-asistente-y-correo.md](specs/SPEC-20-canales-asistente-y-correo.md) — Especificación de canales del asistente y correo.
* [madybot-clasificador-intenciones.md](specs/madybot-clasificador-intenciones.md) — Clasificador Naive-Bayes y evaluador offline para Madybot.
