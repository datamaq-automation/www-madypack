// ESLint para el JavaScript del sitio (frontend/assets/js). Solo desarrollo: no se empaqueta.
import js from "@eslint/js";
import globals from "globals";

export default [
  { ignores: ["node_modules/", "backend/"] },
  js.configs.recommended,
  {
    files: ["frontend/assets/js/**/*.js"],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: "module",
      globals: { ...globals.browser },
    },
    /* console suelto prohibido: la depuración pasa por medicion/depuracion.js (mpDebug), la única excepción. */
    rules: { "no-console": "error" },
  },
  /* JS embebido en frontend/*.html (backend/tools/lint_html_inline.py lo extrae con este nombre virtual).
     mpTrack y mpDebug los publican scripts anteriores de la misma página; un catch vacío es a propósito
     (la medición nunca debe romper el formulario); textoMinimo solo se usa en el modo «original». */
  {
    files: ["frontend/assets/js/_inline/**/*.js"],
    languageOptions: { globals: { mpTrack: "readonly", mpDebug: "readonly" } },
    rules: {
      "no-empty": ["error", { allowEmptyCatch: true }],
      "no-unused-vars": ["error", { caughtErrors: "none", varsIgnorePattern: "^textoMinimo$" }],
    },
  },
  {
    files: ["frontend/assets/js/medicion/depuracion.js"],
    rules: { "no-console": "off" },
  },
];
