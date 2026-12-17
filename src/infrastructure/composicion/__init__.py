# SPDX-License-Identifier: AGPL-3.0-or-later
"""Raíz de composición (decisión del dueño, 23/11/2026, opción A).

Es el único paquete que conoce a la vez `cotizaciones` y `presupuestador`. Arma las piezas que
necesita la app (hoy: la fuente de precios) y se las pasa a `crear_app` como parámetros. Ni
`cotizaciones` ni `presupuestador` se importan entre sí.

    entorno ──► composicion.fuentes_precios.elegir()
                    │  (registro: nombre -> fabricante)
                    ├── sin_precios      -> SinPreciosGateway            (por defecto)
                    ├── costeador_yaml   -> presupuestador (YAML de costos, fuera del repo)
                    └── xubio, tabla_propia: reservadas (no implementadas)
                    ▼
    infrastructure.fastapi.app.crear_app(ajustes, fuente_precios=...)
"""
