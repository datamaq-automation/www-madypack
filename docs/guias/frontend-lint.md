# Lint del JavaScript del sitio (ESLint, solo desarrollo)

Estado: 30/11/2026. Issue #246, opción A (ESLint con Node solo en desarrollo; nada en el servidor).

## Qué se revisa

`frontend/assets/js/**/*.js`, con la configuración `eslint.config.mjs` y las versiones fijadas en `package.json`
(y su `package-lock.json`).

## Cómo se instala (una vez, en la máquina de desarrollo)

1. Node 20 o más nuevo, con npm.
2. En la raíz del repo: `npm ci --ignore-scripts`.

Después, `./scripts/ci.sh` corre el lint. Si falta Node o `node_modules`, el paso se informa como omitido y el CI
sigue (no rompe el gate de Python). Para que el lint cuente, instalar Node y hacer `npm ci` en la máquina donde se corre el CI.

## En el servidor

No se instala nada. `package.json`, `package-lock.json`, `eslint.config.mjs` y `.gitattributes` están marcados
`export-ignore`: el paquete que arma `scripts/empaquetar.sh` (git archive) no los incluye.

## Cambiar una versión

Editar `package.json`, correr `npm install --package-lock-only --ignore-scripts`, y revisar que el lint siga en verde.

## Consola (`no-console`)

Está prohibido escribir con `console` en `frontend/assets/js`, con una única excepción: `medicion/depuracion.js`, que
expone `mpDebug` para la depuración controlada (ver `docs/referencia/medicion-gtm.md`, sección de depuración). Para depurar, usar
`mpDebug` y no `console.log`.

## HTML y CSS sin Node (#240, ítem 2, opción C)

Decisión técnica de la orquestadora (04/12/2026). Lo que no necesita Node corre siempre, en cualquier máquina, como
pruebas de pytest que solo leen los archivos de `frontend/`:

- `backend/tests/frontend/test_validacion_html_css.py` (#421): etiquetas sin cerrar o de más, `<img>` sin `alt`, `id`
  repetidos, y llaves o comentarios desbalanceados en el CSS.
- `backend/tests/frontend/test_referencias_internas.py`: cada `href`, `src` y `srcset` local de `index.html`,
  `404.html` y `politica-de-privacidad.html` apunta a un archivo que existe.
- `test_versiones*.py`: todo JS y CSS local lleva `?v=__VERSION__`.

ESLint sigue opcional en `./scripts/ci.sh`. Pasa a obligatorio (el gate falla si falta Node) cuando todas las máquinas
que corren el gate tengan Node 20 y `npm ci`. Ese cambio es una línea en `scripts/ci.sh` y se avisa antes.

## HTML con htmlhint (#240, ítem 2)

Opción elegida: **htmlhint** (`htmlhint@1.9.2`, fijado en `package.json`), con las reglas por defecto, sobre
`index.html`, `404.html` y `politica-de-privacidad.html`. Se corre desde `./scripts/ci.sh` junto al lint de JS, con
`node_modules` de `npm ci`. CSS: sigue validado por `test_validacion_html_css.py` (#421), que corre siempre con pytest.
Alternativas descartadas: stylelint (suma ~800 líneas de lock y otro conjunto de reglas) y el validador W3C `vnu.jar`
(exige Java y bajar un jar, no reproducible desde el lock).

Estado: **bloqueante**. htmlhint no corre sobre el fuente de `index.html`, porque ahí los dos modos del CTA están
mezclados (un `<a>` abierto en un modo y cerrado en el otro daba falsos errores). Lo corre `backend/tools/lint_html_modos.py`,
que resuelve cada modo (`original` y `filtro`) con el mismo awk de `deploy/instalar.sh` y valida lo que se publica.
Si falla, `./scripts/ci.sh` falla. Sin Node o sin `npm ci`, el paso se omite con aviso (igual que ESLint; `CI_ESTRICTO=1` lo vuelve error).
Rollback: volver el bloque `htmlhint` de `scripts/ci.sh` a informe y revertir `backend/tools/lint_html_modos.py`.

## Peso de la portada (#240, ítem 4, opción A; #247)

`./scripts/ci.sh` imprime, al final, el peso sin comprimir de `index.html` y de lo que la portada carga (CSS, JS con
los módulos del import map, imágenes con la variante más grande de cada `srcset`, íconos y fuentes). Es solo un
informe: no tiene topes y nunca hace fallar el gate. No cuenta los enlaces que se descargan a pedido (el catálogo PDF)
ni las imágenes que se piden desde el CSS. A mano: `PYTHONPATH=scripts .venv/bin/python -m tools.peso_portada`.
Los topes (opción B) los decide el dueño.

## JS embebido en el HTML (#240, ítem 2)
`eslint frontend/assets/js` no ve el JavaScript que vive dentro de `<script>` en `frontend/*.html` (la mayor parte de `index.html`, ver #76). `./scripts/ci.sh` corre además `python -m tools.lint_html_inline` (con `PYTHONPATH=scripts`): resuelve los bloques `mp-cta` de **los dos modos** (`original` y `filtro`, con el mismo awk de `deploy/instalar.sh`), extrae los `<script>` en línea (sin `src`, JSON ni import map) y corre ESLint sobre cada uno con el nombre virtual `frontend/assets/js/_inline/<página>-<modo>-<n>.js`, que aplica el bloque de `eslint.config.mjs` para `_inline`: `mpTrack` y `mpDebug` como globales (los publican scripts anteriores), `catch` vacío permitido (la medición nunca debe romper el formulario) y `textoMinimo` sin uso permitido (solo se usa en el modo `original`). Con `CI_ESTRICTO=1`, si falta Node o `npm ci`, falla.
