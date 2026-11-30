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
  },
];
