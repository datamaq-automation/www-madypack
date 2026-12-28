// ESLint para el JavaScript del sitio (static/js). Solo desarrollo: no se empaqueta.
import js from "@eslint/js";
import globals from "globals";

export default [
  { ignores: ["node_modules/", "src/", "tests/", "tmp/", ".venv/"] },
  js.configs.recommended,
  {
    files: ["static/js/**/*.js"],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: "module",
      globals: { ...globals.browser },
    },
    /* console suelto prohibido: la depuración pasa por medicion/depuracion.js (mpDebug), la única excepción. */
    rules: {
      "no-console": "error",
      "max-lines": ["error", { max: 400, skipBlankLines: true, skipComments: true }],
    },
  },
  {
    files: ["static/js/*/dominio.js"],
    rules: {
      "no-restricted-globals": ["error", "document", "window", "globalThis", "fetch", "localStorage"],
    },
  },
  /* JS embebido en public/*.html (scripts/tools/lint_html_inline.py lo extrae con este nombre virtual).
     mpTrack y mpDebug los publican scripts anteriores de la misma página; un catch vacío es a propósito
     (la medición nunca debe romper el formulario); textoMinimo solo se usa en el modo «original». */
  {
    files: ["static/js/_inline/**/*.js"],
    languageOptions: { globals: { mpTrack: "readonly", mpDebug: "readonly" } },
    rules: {
      "no-empty": ["error", { allowEmptyCatch: true }],
      "no-unused-vars": ["error", { caughtErrors: "none", varsIgnorePattern: "^textoMinimo$" }],
    },
  },
  {
    files: ["static/js/medicion/depuracion.js"],
    rules: { "no-console": "off" },
  },
];
