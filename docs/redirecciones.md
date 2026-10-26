# Redirecciones de WordPress a la web nueva

Tabla de correspondencias entre las rutas del sitio anterior sobre WordPress y la nueva versión estática con backend FastAPI en `madypack.com.ar`.

## Fuentes consultadas
- **Rendimiento:** `rendimiento-16m/Páginas.csv` (Search Console: URLs con impresiones o clics en los últimos 16 meses).
- **Portada:** Enlaces internos presentes en la portada de WordPress (`urls.txt`).
- **Mapa existente:** Implementación previa en el commit `31b7262` (`cotizaciones.domain.redirecciones`).
- **Indexación:** `indexacion/Problemas críticos.csv` (Search Console: incidencias agregadas de rastreo).
- **Logs Apache:** Registros de acceso de `madypack.com.ar` del 11 al 26/10/2026 resumidos por DevOps.

---

## 1. Redirecciones 301 (Permanentes a la web nueva)

| Origen | Código | Destino | Fuente |
|---|:---:|---|---|
| `/productos/` | 301 | `/#catalogo` | Rendimiento, Mapa existente |
| `/product-category/bolsas-papel/` | 301 | `/#catalogo` | Rendimiento, Mapa existente |
| `/productos/bolsa-de-papel-16x10x24/` | 301 | `/#catalogo` | Rendimiento, Mapa existente |
| `/productos/bolsa-de-papel-22x10x30-blancas-80-gr/` | 301 | `/#catalogo` | Rendimiento, Mapa existente |
| `/productos/bolsa-de-papel-12x08x19-marron-100gr/` | 301 | `/#catalogo` | Rendimiento, Mapa existente |
| `/productos/bolsa-de-papel-30x12x41-marron-100gr/` | 301 | `/#catalogo` | Rendimiento, Mapa existente |
| `/productos/bolsa-de-papel-26x12x36-marron-100gr/` | 301 | `/#catalogo` | Rendimiento, Mapa existente |
| `/productos/bolsa-de-papel-12x08x19-blancas-100gr/` | 301 | `/#catalogo` | Rendimiento, Mapa existente |
| `/productos/bolsa-de-papel-28-x-12-x-41-marron-80gr/` | 301 | `/#catalogo` | Rendimiento, Mapa existente |
| `/productos/bolsa-de-papel-22x10x30-marron100gr/` | 301 | `/#catalogo` | Mapa existente |
| `/productos/1833/` | 301 | `/#catalogo` | Rendimiento, Mapa existente |
| `/productos/pack-papel-higienico/` | 301 | `/#catalogo` | Rendimiento |
| `/tienda/` | 301 | `/#catalogo` | Logs Apache |
| `/bolsas-sustentables/` | 301 | `/#catalogo` | Logs Apache |
| `/productos/servicio-de-impresion-personalizadas-para-cajas-de-carton/` | 301 | `/#catalogo` | Logs Apache |
| `/productos/servicio-de-confeccion-de-bolsas-de-papel/` | 301 | `/#catalogo` | Logs Apache, Mapa existente |
| `/cotizacion/` | 301 | `/#cotizar` | Rendimiento, Mapa existente |
| `/site/quienes-somos/` | 301 | `/quienes-somos/` | Mapa existente |
| `/nosotros/` | 301 | `/quienes-somos/` | Logs Apache |
| `/gracias/` | 301 | `/contacto/` | Logs Apache, Mapa existente |
| `/agradecimiento/` | 301 | `/contacto/` | Logs Apache, Rendimiento, Mapa existente |
| `/politica-de-privacidad/` | 301 | `/politica-de-privacidad.html` | Rendimiento, Mapa existente |

*(Nota: Las páginas institucionales `/quienes-somos/`, `/contacto/` y `/terminos-y-condiciones/` existen tal cual en la web nueva bajo la misma ruta pública; se sirven directamente con HTTP 200 y no requieren redirección externa. Asimismo, la URL canónica de política de privacidad que responde 200 en el sitio actual es `/politica-de-privacidad.html`, por lo que la ruta legacy con barra final `/politica-de-privacidad/` redirige hacia ella).*

---

## 2. Códigos 410 (Gone / Eliminado definitivamente)

| Origen | Código | Destino | Fuente |
|---|:---:|---|---|
| `/checkout/` | 410 | *(sin destino)* | Mapa existente |
| `/mi-cuenta/` | 410 | *(sin destino)* | Logs Apache, Mapa existente |
| `/feed/` | 410 | *(sin destino)* | Logs Apache, Regla general WordPress |
| `/comments/feed/` | 410 | *(sin destino)* | Logs Apache, Regla general WordPress |
| `/wp-json/` | 410 | *(sin destino)* | Regla general WordPress |
| `/wp-content/` | 410 | *(sin destino)* | Regla general WordPress |
| `/wp-cron.php` | 410 | *(sin destino)* | Logs Apache |
| `/wp-admin/admin-ajax.php` | 410 | *(sin destino)* | Logs Apache |
| `/site/...` *(resto salvo quienes-somos)* | 410 | *(sin destino)* | Logs Apache |
| `/prize*` | 410 | *(sin destino)* | Regla general spam |

---

## 3. Páginas de inicio / Sin regla

| Origen | Código | Destino | Fuente |
|---|:---:|---|---|
| `/` | *(sin regla)* | `/` | Rendimiento, Portada |

---

## 4. Sin datos / Pendientes de decisión (sin inventar destino)

| Origen / Motivo | Código | Destino | Fuente |
|---|:---:|---|---|
| `/etapas` | *(sin datos)* | *(sin destino inventado)* | Portada |
| `/actualizaciones` | *(sin datos)* | *(sin destino inventado)* | Portada |
| `/documentos` | *(sin datos)* | *(sin destino inventado)* | Portada |
| `/suscribir` | *(sin datos)* | *(sin destino inventado)* | Portada |
| 5 URLs con error 404 (GSC) | *(sin datos)* | *(sin destino inventado)* | Indexación (Problemas críticos) |
| 4 URLs con Soft 404 (GSC) | *(sin datos)* | *(sin destino inventado)* | Indexación (Problemas críticos) |
| 1 URL con error 4xx (GSC) | *(sin datos)* | *(sin destino inventado)* | Indexación (Problemas críticos) |
| 1 URL excluida por noindex (GSC) | *(sin datos)* | *(sin destino inventado)* | Indexación (Problemas críticos) |
| 30 URLs rastreadas sin indexar (GSC) | *(sin datos)* | *(sin destino inventado)* | Indexación (Problemas críticos) |

---

## 5. Faltan en la web nueva (Recursos estáticos indexados por Googlebot)

Recursos solicitados por Googlebot e indexados recientemente que no se encuentran en la estructura actual del sitio web nuevo. Se registran para decisión de implementación/servicio en vez de redirigir o responder 410:

| Recurso | Estado actual | Observación |
|---|---|---|
| `/web-app-manifest-192x192.png` | *(falta en la web nueva)* | Ícono de PWA legacy; la web actual usa `frontend/icon-192.png` |
| `/web-app-manifest-512x512.png` | *(falta en la web nueva)* | Ícono de PWA legacy; la web actual usa `frontend/icon-512.png` |

*(Verificación de recursos solicitados: `/icon-512.png`, `/icon-192.png` y `/assets/img/og-madypack.jpg` **SÍ existen** en `frontend/` y se sirven con HTTP 200).*
