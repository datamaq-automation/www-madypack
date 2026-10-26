# Redirecciones de WordPress a la web nueva

Tabla de correspondencias entre las rutas del sitio anterior sobre WordPress y la nueva versión estática con backend FastAPI en `madypack.com.ar`.

## Fuentes consultadas
- **Rendimiento:** `rendimiento-16m/Páginas.csv` (Search Console: URLs con impresiones o clics en los últimos 16 meses).
- **Portada:** Enlaces internos presentes en la portada de WordPress (`urls.txt`).
- **Mapa existente:** Implementación previa en el commit `31b7262` (`cotizaciones.domain.redirecciones`).
- **Indexación:** `indexacion/Problemas críticos.csv` (Search Console: incidencias agregadas de rastreo).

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
| `/productos/servicio-de-confeccion-de-bolsas-de-papel/` | 301 | `/#cotizar` | Mapa existente |
| `/cotizacion/` | 301 | `/#cotizar` | Rendimiento, Mapa existente |
| `/site/quienes-somos/` | 301 | `/quienes-somos/` | Mapa existente |
| `/politica-de-privacidad/` | 301 | `/politica-de-privacidad.html` | Rendimiento, Mapa existente |

*(Nota: Las páginas institucionales `/quienes-somos/`, `/contacto/` y `/terminos-y-condiciones/` existen tal cual en la web nueva bajo la misma ruta pública; no requieren redirección externa).*

---

## 2. Códigos 410 (Gone / Eliminado definitivamente)

| Origen | Código | Destino | Fuente |
|---|:---:|---|---|
| `/checkout/` | 410 | *(sin destino)* | Mapa existente |
| `/mi-cuenta/` | 410 | *(sin destino)* | Mapa existente |
| `/agradecimiento/` | 410 | *(sin destino)* | Rendimiento, Mapa existente |
| `/gracias/` | 410 | *(sin destino)* | Mapa existente |
| `/feed/` | 410 | *(sin destino)* | Regla general WordPress |
| `/comments/feed/` | 410 | *(sin destino)* | Regla general WordPress |
| `/wp-json/` | 410 | *(sin destino)* | Regla general WordPress |
| `/wp-content/` | 410 | *(sin destino)* | Regla general WordPress |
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
