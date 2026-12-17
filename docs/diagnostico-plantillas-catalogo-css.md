# Diagnóstico: alineación de `www-madypack` con `srs-spec-backend-fastapi.md`

**Rama:** `refactor/plantillas-catalogo-css` (creada desde `develop` en `1d18bce`, sincronizada `0/0` con `origin/develop`)  
**Referencia:** `/home/agustin/proyectos_software/spec/backend/srs-spec-backend-fastapi.md`  
**Alcance evaluado:** plantillas Jinja2, sitio estático, datos del negocio (`data/`), correos HTML, CSS del sitio, CSP, pruebas `tests/frontend/` + validador AST y variante de activos.

---

## 1. Inventario detallado (`archivo:línea`)

### 1.1. Valores del catálogo, parámetros y sus copias

**Fuente actual en Python:** `src/domain/catalogo/value_objects.py`
- `ANCHOS_MM = (125, 160, 220, 260, 280, 300)` (`:15`)
- `FUELLE_MINIMO_MM = 80` (`:18`), `FUELLE_MAXIMO_MM = 180` (`:21`)
- `CUTOFF_MAXIMO_CM = Decimal(53)` (`:24`)
- `GRAMAJES = (80, 100)` (`:27`)
- `COLORES = ("marron", "blanco")` (`:30`)
- `SOLAPA_MINIMA_CM = Decimal(2)` (`:33`), `SOLAPA_MAXIMA_CM = Decimal(4)` (`:36`)
- `_MM_POR_CM = Decimal(10)` (`:39`) — **queda en código (regla 4)**
- `MEDIDAS` (11 medidas) (`:110-122`)
- `TEXTOS_ANTERIORES` (3 alias de medida nominal 12) (`:127-131`)
- `MANIJAS = ("Con manija", "Sin manija")` (`:134`)
- `PAPELES = ("Kraft marrón", "Kraft blanco")` (`:137`)
- `LOGOS = ("Sin logo", "Con logo")` (`:140`)
- `MAX_BOLSAS = 10` (`:143`)
- `CANTIDAD_MINIMA = 1000` (`:148`)
- `CANTIDAD_MAXIMA = 10_000_000` (`:152`) — **queda en código (regla 4)**

**Copias fuera de `value_objects.py`:**
- **Plantillas (`templates/`):**
  - `templates/sections/cotizar.html.j2:47-48` (`Kraft marrón`, `Kraft blanco`), `:55-56` (`Con manija`, `Sin manija`), `:63-74` (11 `<option>` de `MEDIDAS`), `:80-81` (`Sin logo`, `Con logo`).
  - `templates/base.html.j2:9` (meta description editorial: menciona `Kraft marrón y kraft blanco`, `1.000 unidades`).
- **YAML (`content/`):**
  - `content/catalogo.yaml:5-51`: usa los nombres de `PAPELES`, `MANIJAS` y `LOGOS` en tarjetas del catálogo; además incluye `estilo_media` (`:13`, `:24`, `:35`, `:46`, `:57`) con CSS inline.
  - `content/asistente/textos.yaml:14`: menciona `"Kraft marrón o Kraft blanco"`.
- **JavaScript (`static/js/cotizacion/`):**
  - `static/js/cotizacion/dominio.js:5`: `export const MAX_LINEAS = 10;` (copia de `MAX_BOLSAS`).
  - `static/js/cotizacion/dominio.js:6`: `export const MINIMO_TOTAL = 1000;` (copia de `CANTIDAD_MINIMA`).
  - `static/js/cotizacion/validacion.js:4`: `export const MIN_TOTAL_PEDIDO = 1000;` (copia de `CANTIDAD_MINIMA`).
  - `static/js/cotizacion/arranque.js:7,54,55,134,139` y `static/js/cotizacion/lineas.js:6,46,52`: consumen esas constantes locales.
- **HTML generado (`public/index.html`):**
  - `public/index.html:287-335` (tarjetas del catálogo), `:501-535` (opciones `<select>`).

### 1.2. Usos de `Medida`, `Combinacion` y constantes en `src/`

- `MEDIDAS`: **8 archivos** (`src/domain/catalogo/value_objects.py`, `src/domain/catalogo/services.py`, `src/domain/asistente/value_objects.py`, `src/domain/asistente/services.py`, `src/domain/cotizaciones/services.py`, `src/application/precios/use_cases/valores_de_lista.py`, `src/infrastructure/composicion/costo_sku.py`, `src/infrastructure/fastapi/routers/cotizaciones.py`).
- `PAPELES`: **10 archivos** (los 8 anteriores + `src/domain/precios/value_objects.py`, `src/adapters/costeo/gateways/parametros_combinacion_json.py`, `src/application/asistente/gateways/dcg.py` — sin `services.py` de asistente).
- `MANIJAS`: **8 archivos** (`domain/catalogo/{value_objects,services}.py`, `domain/asistente/value_objects.py`, `domain/cotizaciones/services.py`, `application/asistente/gateways/dcg.py`, `application/precios/use_cases/valores_de_lista.py`, `infrastructure/composicion/costo_sku.py`, `infrastructure/fastapi/routers/cotizaciones.py`).
- `LOGOS`: **8 archivos** (mismos 8 que `MANIJAS`).
- `TEXTOS_ANTERIORES`: **2 archivos** (`src/domain/catalogo/value_objects.py`, `src/domain/asistente/services.py`).
- `MAX_BOLSAS`: **2 archivos** (`src/domain/catalogo/value_objects.py`, `src/domain/cotizaciones/services.py`).
- `CANTIDAD_MINIMA`: **5 archivos** (`src/domain/catalogo/value_objects.py`, `src/domain/cotizaciones/services.py`, `src/domain/asistente/entities.py`, `src/adapters/precios/gateways/parametros_precios.py`, `src/infrastructure/fastapi/routers/cotizaciones.py`).
- `CANTIDAD_MAXIMA`: **2 archivos** (`src/domain/catalogo/value_objects.py`, `src/domain/cotizaciones/services.py`).
- Límites de máquina (`ANCHOS_MM`, `FUELLE_MINIMO_MM`, `FUELLE_MAXIMO_MM`, `CUTOFF_MAXIMO_CM`, `GRAMAJES`, `COLORES`, `SOLAPA_MINIMA_CM`, `SOLAPA_MAXIMA_CM`, `_MM_POR_CM`): **2 archivos** (`src/domain/catalogo/value_objects.py`, `src/domain/catalogo/services.py`).
- `Medida`: **8 archivos** (`domain/catalogo/{value_objects,services}.py`, `domain/cotizaciones/entities.py`, `domain/asistente/{value_objects,services}.py`, `application/cotizaciones/mappers/mensajes.py` —como texto en tabla? no, match de docstring/tipo—, `adapters/cotizaciones/gateways/precios/correspondencia.py`, `infrastructure/fastapi/cotizador_asistente.py`).
- `Combinacion`: **14 archivos** en `domain/`, `application/`, `adapters/` e `infrastructure/`.

### 1.3. Generadores estáticos, opciones Jinja2 e invocadores

- `src/infrastructure/operacion/generar_sitio.py`:
  - Importa `jinja2` directamente (`:12`).
  - `crear_entorno()` (`:57-66`): `FileSystemLoader(templates/)`, `autoescape=select_autoescape(["html", "j2"])`, `keep_trailing_newline=True`, **sin** `StrictUndefined`, **sin** `trim_blocks`, **sin** `lstrip_blocks`; registra `policies["json.dumps_kwargs"] = {"ensure_ascii": False}` y `globals["mapa_modulos_js"]`.
- `src/infrastructure/operacion/generar_politica_privacidad.py`:
  - Importa `jinja2` directamente (`:11`).
  - `renderizar()` (`:43-51`): `FileSystemLoader(...)`, `autoescape=select_autoescape(["html", "j2"])`, `trim_blocks=True`, `lstrip_blocks=True`, `keep_trailing_newline=True`, **sin** `StrictUndefined`.
- **Invocadores actuales:**
  - `tests/frontend/`: `test_inicio_sincronizado.py:6,14`, `test_politica_privacidad_sincronizada.py:10,19`, `test_generar_sitio.py:8`, `test_versiones_modulos_js.py:18`, `test_versiones_portada.py:13`.
  - `AGENTS.md:32-33`: documenta `python -m infrastructure.operacion.generar_politica_privacidad` y `generar_sitio`.
  - `scripts/empaquetar.sh:54-61`: mueve `static/` → `public/assets/` y exige `public/assets/css/estilos.css` y `public/assets/js/asistente/asistente.js`.
  - `deploy/instalar.sh:366,380`: escribe `public/assets/js/medicion-config.js` y `formulario-config.js`.
  - `scripts/ci.sh` / `pre-merge.sh` / `verificar-instalador.sh`: ejecutan `pytest` (donde corren los tests de sincronía).

### 1.4. Archivos de `public/`

- **Generados (2):** `public/index.html`, `public/politica-de-privacidad.html`.
- **Escritos a mano (11):** `public/404.html`, `public/apple-touch-icon.png`, `public/favicon-32.png`, `public/favicon.ico`, `public/google1a6f840dc439314e.html`, `public/.htaccess`, `public/icon-192.png`, `public/icon-512.png`, `public/robots.txt`, `public/sitemap.xml`, `public/site.webmanifest`.
- **En empaquetado (variante copia, no versionado):** `public/assets/` (hoy falta en `.gitignore`).

### 1.5. Correos HTML

1. `mensaje_madypack` (`src/application/cotizaciones/mappers/mensajes.py:128-160`, HTML literal `:139-149`): escapa filas y celdas vía `html.escape` en `_tabla()` (`:66-67`) y `_pedido_html()` (`:109`). Enviado por `EnviadorDeMailsUseCase` (`envio_mails.py:94`) y `ReenviarPendientesUseCase` (`reenviar_pendientes.py:123`) mediante `CorreoGateway.enviar()`.
2. `_mensaje_consulta` (`src/application/cotizaciones/mappers/mensajes.py:163-190`, HTML literal `:172-180`): escapa filas vía `_tabla()`. Invocado por `mensaje_madypack` cuando `canal_entrada == "correo"`.
3. `mensaje_confirmacion` (`src/application/cotizaciones/mappers/mensajes.py:193-248`, HTML literal `:209-230`): escapa `nombre` (`:213`), `url_whatsapp()` (`:224`), `_pedido_html` y `_tabla`. Enviado vía `mensaje_al_cliente` por `EnviadorDeMailsUseCase` (`:145`) y `ReenviarPendientesUseCase` (`:125`).
4. `mensaje_whatsapp_consulta` (`src/application/cotizaciones/mappers/mensajes.py:251-288`, HTML literal `:262-275`): escapa `nombre` (`:266`), `url_whatsapp()` (`:269`). Enviado vía `mensaje_al_cliente` cuando `canal_entrada == "correo"`.
5. `mensaje_de_prueba` (`src/infrastructure/operacion/probar_correo.py:25-45`, HTML literal `:33-39`): interpola `fecha` UTC. Enviado por `ejecutar_prueba()` mediante `CorreoGateway.enviar()`.

### 1.6. Auditoría CSS (`static/css/`) contra las 7 reglas

| Hoja | Líneas (efectivas) | R1 Colores fuera `tokens.css` | R2 BEM / `mp-` | R3 `!important` fuera `reduced-motion` | R4 Breakpoints en `tokens.css` | R5 Modo oscuro fuera `tokens.css` | R6 `style=` / `<style>` | R7 URLs relativas |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `tokens.css` | 109 (90) | 0 (es la fuente) | 0 (`woff2` en `@font-face`) | 2 (`.mp-only-light`, `.mp-only-dark` `:108-109`) | Falta comentario `/* breakpoints: ... */` | 0 (es la fuente) | N/A | 1 (`url("../fonts/...")` ok) |
| `estilos.css` | 704 (596, **>400**) | **12** `rgba()` (`:118,:122,:131,:398,:410,:413,:418,:421,:460,:486,:637`) | `has-consent-banner` | 0 (`:15` está dentro de `reduced-motion`) | Usa `1240, 1023, 768, 639` sin declarar | **2** (`:361-362` `.mp-input::placeholder`) | N/A | 1 (`url("../icons/chevron.svg")` ok) |
| `asistente.css` | 74 (70) | **3** `rgba()` (`:8,:11,:27`) | `has-consent-banner` | 0 | Usa `768` sin declarar | 0 | N/A | 0 |
| `legales.css` | 27 (22) | 0 | **5** (`back`, `eyebrow`, `legal`, `skip`, `updated`) | 0 | 0 | 0 | N/A | 0 |

Además, en plantillas y generado:
- `templates/components/catalogo.html.j2:3` y `content/catalogo.yaml:13,24,35,46,57` generan **3 atributos `style=`** en `public/index.html:288,300,336` (por eso `deploy/csp-report-only.tmpl:3` mantiene `style-src-attr 'unsafe-inline'`).
- En `templates/base.html.j2:121-124` y `templates/pages/politica-de-privacidad.html.j2:24-25` los `href` son relativos (`assets/css/...`) en vez de `/assets/css/...`.

---

## 2. Comparación contra reglas del alcance

| Regla / Ítem del alcance | Estado | Evidencia actual |
| :--- | :--- | :--- |
| 1. Generador único (`infrastructure/plantillas/` + `cli/generar_sitio.py`) + `StrictUndefined`, `trim_blocks`, `lstrip_blocks`, comentario `GENERADO` | **No cumple** | Dos scripts en `infrastructure/operacion/` importan `jinja2`; sin `StrictUndefined`; sin comentario `GENERADO`. |
| 2. Carpetas `templates/sitio/` y `data/sitio/` | **No cumple** | Hoy están en `templates/` y `content/`. |
| 3. `data/catalogo.yaml` + esquema + puerto + `YamlCatalogoGateway` + VO `Catalogo` | **No cumple** | Valores fijos en `src/domain/catalogo/value_objects.py`. |
| 4. Sin copias en plantillas, YAML ni JS (`<script type="application/json">`) | **No cumple** | Copias en `cotizar.html.j2`, `dominio.js`, `validacion.js`, `catalogo.yaml`. |
| 5. 5 correos HTML en `templates/correos/` (`.html.j2`/`.txt.j2`) + `_tokens.j2` + `renderizar` por constructor | **No cumple** | 4 HTML literales en `mensajes.py` y 1 en `probar_correo.py`. |
| 6. CSS del sitio (división >400 lín., colores en `tokens.css`, `!important`, dark mode, breakpoints, BEM sin `estilo_media`, `/assets/css/...`) | **No cumple** | `estilos.css` tiene 596 líneas efectivas, 12 `rgba()`, dark mode en `:361-362`, `estilo_media` con `style=`, `tokens.css` tiene 2 `!important` y sin breakpoints declarados; `href` relativos. |
| 7. CSP sin `style-src-attr 'unsafe-inline'` | **No cumple** | Presente en `deploy/csp-report-only.tmpl:3`. |
| 8. Pruebas `tests/frontend/` (`test_css.py`, sincronía genérica, textos catálogo) + Regla 10 en validador | **No cumple** | No existe `test_css.py` ni verificación de Regla 10 en `tests/test_architecture.py`. |
| 9. Variante de activos «Copia» en `srs-spec-www-madypack.md` + `public/assets/` en `.gitignore` | **No cumple** | `srs-spec-www-madypack.md:139` dice «variante Alias»; `.gitignore` no incluye `public/assets/`. |

**Anotaciones fuera de alcance (no se modifican aquí):**
- En `src/domain/*/`, persistencia usa `repositories.py` en lugar de `ports.py`; existen `application/*/dtos/` y `adapters/*/view_models/` o gateways fuera de la estructura objetivo en `costeo`, `precios` y `asistente` (las excepciones de `asistente/gateways/` siguen declaradas en `tests/test_architecture.py`).

---

## 3. Riesgos identificados

1. **Cambios visibles en `public/index.html` y `public/politica-de-privacidad.html`:**
   - Activar `trim_blocks` y `lstrip_blocks` en `generar_sitio.py`, agregar `<!-- GENERADO desde ... -->` y reemplazar `style=` de `estilo_media` por modificadores BEM modifica el HTML generado; además los tests `test_inicio_sincronizado.py` y `test_cta_modos.py` (`HUELLA_ORIGINAL`) verifican coincidencia exacta. Se debe validar que el texto visible y las capturas desktop/mobile en claro/oscuro no cambien.
2. **División de `estilos.css` y script de empaquetado:**
   - `scripts/empaquetar.sh:60` exige `public/assets/css/estilos.css`; al dividir a `inicio.css` o `inicio/{seccion}.css`, hay que actualizar `empaquetar.sh` en el mismo lote o antes de verificar empaquetado.
3. **Compatibilidad de `TEXTOS_ANTERIORES`:**
   - Cotizaciones guardadas en SQLite pueden contener medidas históricas (`12 x 8 x 19 cm`, etc.). `Catalogo` debe conservar el mapeo `TEXTOS_ANTERIORES` al normalizar `Medida` y no mostrarlos en opciones públicas.
4. **Rutas fijas en despliegue y tests:**
   - `deploy/instalar.sh`, `tests/frontend/` y `AGENTS.md` referencian `infrastructure.operacion.generar_sitio`, `templates/` y `content/`. Los tests y `AGENTS.md` deben migrarse junto con el cambio de rutas.
5. **Import map, CSP y umbral de cobertura (>= 93 %):**
   - Cambiar `href` de CSS no afecta el import map JS, pero pasar `style=` a clases permite quitar `style-src-attr 'unsafe-inline'` de `deploy/csp-report-only.tmpl` (cualquier test que verifique `csp-report-only.tmpl` debe seguir pasando). Los módulos nuevos (`YamlCatalogoGateway`, `Catalogo`, `entorno.py`, `sitio.py`, `cli/generar_sitio.py`) requieren tests unitarios para no bajar la cobertura.
6. **Correos recibidos por clientes:**
   - Migrar `mensajes.py` y `probar_correo.py` a Jinja2 (`.html.j2` y `.txt.j2`) con `_tokens.j2` debe conservar idéntico texto plano y estructura visual para no alterar lo que reciben clientes ni ventas.

---

## 4. Plan de implementación (Fase 1 — Commits atómicos)

Cada paso genera un único commit atómico con firma DCO (`git commit -s`) y deja `./scripts/ci.sh` en verde. No se mezclan traslados de archivos (`git mv`) con cambios de lógica.

### Paso 1 — `refactor(plantillas): crear entorno Jinja2 único en infrastructure/plantillas`
- **Archivos:**
  - Crear `src/infrastructure/plantillas/__init__.py` (0 bytes) y `src/infrastructure/plantillas/entorno.py` (`crear_entorno()` con `StrictUndefined`, `trim_blocks=True`, `lstrip_blocks=True`, `select_autoescape(["html", "html.j2"])` y `renderizar()`).
  - Actualizar `tests/test_architecture.py` (`permitidos_por_carpeta["plantillas"] = None`).
  - Delegar `generar_sitio.py` y `generar_politica_privacidad.py` en `entorno.py`; ajustar `politica-de-privacidad.html.j2` si `StrictUndefined` exige `.get()`.
- **Verificación:** `./scripts/ci.sh` + `pytest tests/frontend/`.
- **Impacto público/correos:** Sin cambio visible si el HTML generado coincide byte a byte (si `trim_blocks`/`lstrip_blocks` altera espacios en `public/index.html`, **requiere OK del dueño** antes de regenerar `public/`).

### Paso 2 — `refactor(plantillas): unificar generador estático y CLI en cli/generar_sitio.py`
- **Archivos:**
  - Crear `src/infrastructure/plantillas/sitio.py` (`Pagina`, `PAGINAS`, `ARCHIVOS_A_MANO`) y `src/infrastructure/cli/__init__.py` (0 bytes) + `src/infrastructure/cli/generar_sitio.py` (soporta `--verificar`).
  - Actualizar `templates/base.html.j2` y `templates/pages/politica-de-privacidad.html.j2` para emitir `<!-- GENERADO desde templates/{{ plantilla_origen }}: no editar -->` tras `<!DOCTYPE html>`, y regenerar `public/index.html` y `public/politica-de-privacidad.html`.
  - Retirar `generar_sitio.py` y `generar_politica_privacidad.py` de `src/infrastructure/operacion/` (y actualizar `EXCEPCIONES` en `tests/test_architecture.py` si `operacion/` queda solo con scripts programados).
  - Actualizar `tests/frontend/test_generar_sitio.py`, `test_inicio_sincronizado.py`, `test_politica_privacidad_sincronizada.py`, `test_versiones_*.py` y `test_cta_modos.py` si cambia la huella por el comentario.
- **Verificación:** `./scripts/ci.sh` + `PYTHONPATH=src .venv/bin/python -m infrastructure.cli.generar_sitio --verificar`.
- **Impacto público/correos:** Solo agrega comentario HTML `<!-- GENERADO ... -->` (no visible en pantalla; **requiere OK del dueño** por tocar `public/*.html`).

### Paso 3 — `refactor(plantillas): mover plantillas del sitio a templates/sitio/`
- **Archivos:**
  - `git mv` de `templates/base.html.j2`, `templates/pages/`, `templates/sections/`, `templates/components/` hacia `templates/sitio/`.
  - Actualizar rutas relativas en `src/infrastructure/plantillas/sitio.py` y `extends`/`include` en `templates/sitio/`.
  - Actualizar rutas en `tests/frontend/`.
- **Verificación:** `./scripts/ci.sh` + `generar_sitio --verificar`.
- **Impacto público/correos:** Ninguno (solo cambia el comentario `plantilla_origen` si incluye `sitio/`).

### Paso 4 — `refactor(datos): mover textos editoriales de content/ a data/sitio/`
- **Archivos:**
  - `git mv` de `content/*.yaml` y `content/asistente/` (lo editorial del sitio) hacia `data/sitio/`.
  - Actualizar rutas en `src/infrastructure/plantillas/sitio.py` y `tests/frontend/`.
- **Verificación:** `./scripts/ci.sh` + `generar_sitio --verificar`.
- **Impacto público/correos:** Ninguno.

### Paso 5 — `feat(catalogo): definir data/catalogo.yaml, puerto, YamlCatalogoGateway y VO Catalogo`
- **Archivos:**
  - Crear `data/catalogo.yaml` con `medidas`, `papeles`, `manijas`, `logos`, `textos_anteriores`, `max_bolsas`, `cantidad_minima` y límites de máquina (`anchos_mm`, `fuelle_minimo_mm`, `fuelle_maximo_mm`, `cutoff_maximo_cm`, `gramajes`, `colores`, `solapa_minima_cm`, `solapa_maxima_cm`).
  - Crear `Catalogo` (VO) en `src/domain/catalogo/value_objects.py`, puerto `CatalogoGateway` en `src/domain/catalogo/ports.py`, y `YamlCatalogoGateway` (con validación estricta de esquema) en `src/adapters/catalogo/gateways/yaml_catalogo.py`.
  - Mantener `_MM_POR_CM` y `CANTIDAD_MAXIMA` como constantes en código (regla 4).
  - Agregar tests unitarios de esquema y `Catalogo` en `tests/catalogo/`.
- **Verificación:** `./scripts/ci.sh`.
- **Impacto público/correos:** Ninguno.

### Paso 6 — `refactor(catalogo): migrar usos de constantes de dominio hacia Catalogo`
- **Archivos:**
  - Actualizar `src/domain/catalogo/services.py`, `src/domain/cotizaciones/services.py`, `src/domain/asistente/`, `src/application/precios/use_cases/valores_de_lista.py`, `src/adapters/costeo/gateways/parametros_combinacion_json.py`, `src/adapters/precios/gateways/parametros_precios.py`, `src/infrastructure/composicion/` y `src/infrastructure/fastapi/routers/cotizaciones.py` para consumir `Catalogo` cargado desde `YamlCatalogoGateway` en lugar de tuplas globales.
  - Actualizar tests afectados en `tests/`.
- **Verificación:** `./scripts/ci.sh`.
- **Impacto público/correos:** Ninguno (se preserva compatibilidad exacta de `TEXTOS_ANTERIORES` para cotizaciones guardadas).

### Paso 7 — `refactor(frontend): eliminar copias del catálogo en HTML y JS vía JSON embebido`
- **Archivos:**
  - Hacer que `src/infrastructure/plantillas/sitio.py` cargue el catálogo con `YamlCatalogoGateway` e inyecte `<script type="application/json" id="catalogo-datos">` en `templates/sitio/sections/cotizar.html.j2` (y genere `<option>` desde `catalogo.medidas`, `papeles`, `manijas`, `logos`).
  - Actualizar `static/js/cotizacion/dominio.js`, `validacion.js`, `arranque.js` y `lineas.js` para leer `MAX_LINEAS`, `MINIMO_TOTAL` y opciones desde `#catalogo-datos` en lugar de constantes escritas a mano (`MAX_LINEAS = 10`, `MINIMO_TOTAL = 1000`, `MIN_TOTAL_PEDIDO = 1000`).
  - Regenerar `public/index.html` y actualizar `tests/frontend/test_index_script_en_linea.py` y tests JS.
- **Verificación:** `./scripts/ci.sh` (incluye `eslint` y `htmlhint`).
- **Impacto público/correos:** Agrega `<script type="application/json">` y genera `<option>` desde `data/catalogo.yaml` (**requiere OK del dueño** por modificar `public/index.html` y orden/texto si difiriera, aunque los valores visibles serán idénticos).

### Paso 8 — `refactor(correos): migrar los 5 correos HTML y texto plano a templates/correos/`
- **Archivos:**
  - Crear `templates/correos/_tokens.j2`, `_macros.html.j2` y las plantillas `.html.j2` + `.txt.j2` para los 4 correos de `mensajes.py` y el correo de prueba de `probar_correo.py`.
  - Inyectar `renderizar` por constructor en el gateway de correo (`adapters/cotizaciones/gateways/correo/`) / casos de uso sin acoplar `application/` ni `adapters/` a `jinja2`.
  - Eliminar los 5 literales `<!DOCTYPE html>` de `src/application/cotizaciones/mappers/mensajes.py` y `src/infrastructure/operacion/probar_correo.py`.
  - Agregar tests de renderizado (`.html.j2` y `.txt.j2`, `StrictUndefined`, sin `<style>`/`<link>`, tokens sincronizados con `tokens.css`) en `tests/infrastructure/test_plantillas_correos.py`.
- **Verificación:** `./scripts/ci.sh` + comparación exacta de texto plano y HTML antes/después con contexto de ejemplo.
- **Impacto público/correos:** **Requiere OK del dueño** (toca plantillas de correos enviados a clientes).

### Paso 9 — `refactor(css): consolidar colores, modo oscuro, breakpoints y !important en tokens.css`
- **Archivos:**
  - Mover los 15 `rgba()` de `estilos.css` (`12`) y `asistente.css` (`3`) a variables en `static/css/tokens.css`.
  - Mover las reglas de modo oscuro de `estilos.css:361-362` a `tokens.css`.
  - Declarar `/* breakpoints: 1240px 1023px 768px 639px */` en `tokens.css`.
  - Eliminar los 2 `!important` de `.mp-only-light`/`.mp-only-dark` en `tokens.css:108-109` (dejando `!important` solo dentro de `prefers-reduced-motion`).
  - Normalizar las 5 clases de `static/css/legales.css` y `politica-de-privacidad.html.j2` al prefijo `mp-` (`mp-legal-*`).
- **Verificación:** `./scripts/ci.sh` + capturas desktop/mobile en claro y oscuro.
- **Impacto público/correos:** Refactor visual neutro (**requiere OK del dueño** si se regenera `politica-de-privacidad.html`).

### Paso 10 — `refactor(css): dividir estilos.css en inicio/{seccion}.css y actualizar empaquetado`
- **Archivos:**
  - Dividir `static/css/estilos.css` (596 líneas efectivas) en `static/css/inicio/{base,hero,catalogo,cotizar,faq,pie}.css` (o equivalente `< 400` líneas cada uno).
  - Enlazar las hojas en `templates/sitio/pages/inicio.html.j2` y eliminar `static/css/estilos.css`.
  - Actualizar `scripts/empaquetar.sh:60` para verificar las nuevas hojas en lugar de `public/assets/css/estilos.css`.
- **Verificación:** `./scripts/ci.sh` + `scripts/empaquetar.sh` (sin desplegar) + capturas desktop/mobile.
- **Impacto público/correos:** Cambian los `<link rel="stylesheet">` en `public/index.html` (**requiere OK del dueño**).

### Paso 11 — `refactor(css): reemplazar estilo_media inline por modificadores BEM`
- **Archivos:**
  - Definir modificadores BEM en `static/css/inicio/catalogo.css` (ej. `mp-card__media--blanca-manija`, etc.) con `--l`, `--w`, `--h`.
  - Reemplazar `estilo_media` en `data/catalogo.yaml` / `data/sitio/catalogo.yaml` por `modificador_media` y quitar `style="..."` de `templates/sitio/components/catalogo.html.j2`.
  - Regenerar `public/index.html`.
- **Verificación:** `./scripts/ci.sh` + `grep 'style=' public/*.html` vacío + capturas desktop/mobile.
- **Impacto público/correos:** Elimina 3 atributos `style=` en `public/index.html` (**requiere OK del dueño**).

### Paso 12 — `refactor(html): usar rutas absolutas /assets/css/... en plantillas del sitio`
- **Archivos:**
  - Cambiar `assets/css/...` por `/assets/css/...` en `templates/sitio/base.html.j2` y `templates/sitio/pages/politica-de-privacidad.html.j2`.
  - Regenerar `public/index.html` y `public/politica-de-privacidad.html`.
- **Verificación:** `./scripts/ci.sh` + pruebas de referencias internas.
- **Impacto público/correos:** Cambia `href` en `public/*.html` (**requiere OK del dueño**).

### Paso 13 — `chore(seguridad): quitar style-src-attr 'unsafe-inline' de csp-report-only.tmpl`
- **Archivos:**
  - Editar `deploy/csp-report-only.tmpl:3` para dejar `style-src 'self'` sin `style-src-attr 'unsafe-inline'`.
- **Verificación:** `./scripts/ci.sh` + `scripts/verificar-instalador.sh`.
- **Impacto público/correos:** Ninguno en textos públicos; endurece la plantilla CSP.

### Paso 14 — `test(frontend): agregar test_css.py y reforzar pruebas de sincronía y catálogo`
- **Archivos:**
  - Crear `tests/frontend/test_css.py` validando las 7 reglas de «Estilos CSS» (colores, BEM/`mp-`, `!important`, breakpoints, dark mode, sin `style=`/`<style>`, URLs relativas, llaves/comentarios balanceados, sin hojas muertas) y consistencia de tokens con `templates/correos/_tokens.j2`.
  - Reforzar `tests/frontend/` con sincronía genérica sobre `PAGINAS`, verificación de `ARCHIVOS_A_MANO`, existencia de URLs `/assets/...` en `static/` y ausencia de textos literales del catálogo en `templates/sitio/` y `static/`.
- **Verificación:** `./scripts/ci.sh`.
- **Impacto público/correos:** Ninguno.

### Paso 15 — `test(arquitectura): implementar verificación de Regla 10 en tests/test_architecture.py`
- **Archivos:**
  - Agregar en `tests/test_architecture.py` las reglas AST de Regla 10 (`jinja2` solo en `src/infrastructure/plantillas/`, prohibición de `fastapi.templating`/`Jinja2Templates`/`TemplateResponse`, y cero literales `<!DOCTYPE` o `<html` en `src/`).
- **Verificación:** `./scripts/ci.sh` + `pytest tests/test_architecture.py -v`.
- **Impacto público/correos:** Ninguno.

### Paso 16 — `docs: actualizar AGENTS.md, srs-spec-www-madypack.md y .gitignore`
- **Archivos:**
  - Agregar `public/assets/` a `.gitignore`.
  - Actualizar `AGENTS.md` con los nuevos comandos (`infrastructure.cli.generar_sitio`), rutas (`templates/sitio/`, `data/sitio/`, `data/catalogo.yaml`) y variante de activos («Copia»).
  - Actualizar `docs/srs-spec-www-madypack.md` (regla 10 cumplida, variante Copia, breakpoints y tokens de correo).
- **Verificación:** `./scripts/ci.sh` + `./scripts/pre-merge.sh`.
- **Impacto público/correos:** Ninguno.

