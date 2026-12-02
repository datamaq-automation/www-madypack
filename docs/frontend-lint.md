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
expone `mpDebug` para la depuración controlada (ver `docs/medicion-gtm.md`, sección de depuración). Para depurar, usar
`mpDebug` y no `console.log`.
