# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/excepciones.py
"""Excepciones explícitas declaradas para el Guantelete (tests/test_architecture.py)."""

from __future__ import annotations

from dataclasses import dataclass

_ISSUE_481 = "https://github.com/datamaq-automation/www-madypack/issues/481"
_ISSUE_306 = "https://github.com/datamaq-automation/www-madypack/issues/306"
_ISSUE_138 = "https://github.com/datamaq-automation/www-madypack/issues/138"


@dataclass(frozen=True, slots=True)
class Excepcion:
    regla: str
    ruta: str
    motivo: str
    issue: str


EXCEPCIONES: tuple[Excepcion, ...] = (
    # Archivos no-Python legítimos dentro de src/ y tests/ (Regla 9).
    Excepcion(
        regla="test_arbol_canonico",
        ruta="src/adapters/cotizaciones/gateways/precios/correspondencia_xubio.json",
        motivo="Tabla JSON de correspondencia Xubio junto al gateway.",
        issue=_ISSUE_481,
    ),
    Excepcion(
        regla="test_arbol_canonico",
        ruta="tests/frontend/js/equivalencia_formulario.mjs",
        motivo="Módulo auxiliar de pruebas de equivalencia JS.",
        issue=_ISSUE_481,
    ),
    Excepcion(
        regla="test_arbol_canonico",
        ruta="tests/unit/asistente/corpus/frases.yaml",
        motivo="Corpus sintético de regresión del asistente.",
        issue=_ISSUE_481,
    ),
    # Puentes temporales para las tareas programadas ya instaladas en el servidor.
    *(
        Excepcion(
            regla="test_arbol_canonico",
            ruta=f"src/infrastructure/operacion/{modulo}.py",
            motivo="Puente a src/infrastructure/cli; retiro en su docstring.",
            issue=_ISSUE_306,
        )
        for modulo in (
            "estado_respaldo",
            "exportar_cotizaciones",
            "reenviar_pendientes",
            "respaldar_base",
            "retencion",
        )
    ),
    # Unidades systemd en deploy/ referenciadas por scripts y tests sin sufijo .ejemplo.
    *(
        Excepcion(
            regla="test_deploy_sin_config_real_ni_secretos",
            ruta=ruta,
            motivo="Plantilla de unidad systemd referenciada por tests/deploy/.",
            issue=_ISSUE_306,
        )
        for ruta in (
            "deploy/madypack-export-cotizaciones.service",
            "deploy/madypack-export-cotizaciones.timer",
            "deploy/madypack-reenviar-pendientes.service",
            "deploy/madypack-reenviar-pendientes.timer",
            "deploy/madypack-respaldo-r2.service",
            "deploy/madypack-respaldo-r2.timer",
            "deploy/madypack-respaldo.service",
            "deploy/madypack-respaldo.timer",
            "deploy/staging-madypack.service",
        )
    ),
    # Excepciones vigentes de CSS/HTML inline del sitio público.
    Excepcion(
        regla="test_css_reglas",
        ruta="static/css/tokens.css",
        motivo=".mp-only-light y .mp-only-dark usan !important para alternar íconos de tema.",
        issue=_ISSUE_138,
    ),
    Excepcion(
        regla="test_css_reglas",
        ruta="templates/sitio/components/catalog.html.j2",
        motivo="Atributo style con variables CSS --l/--w/--h de tarjetas de catálogo.",
        issue=_ISSUE_138,
    ),
    Excepcion(
        regla="test_css_reglas",
        ruta="public/index.html",
        motivo="HTML generado desde catalog.html.j2 con variables CSS --l/--w/--h.",
        issue=_ISSUE_138,
    ),
    # Excepciones vigentes de script inline anti-FOUC y entrypoints modulares por sección.
    *(
        Excepcion(
            regla="test_js_html_reglas",
            ruta=ruta,
            motivo="Incluye script síncrono anti-FOUC (con hash en CSP) y entrypoints por sección.",
            issue=_ISSUE_138,
        )
        for ruta in (
            "templates/sitio/base.html.j2",
            "templates/sitio/pages/privacy-policy.html.j2",
            "public/404.html",
            "public/index.html",
            "public/politica-de-privacidad.html",
        )
    ),
)
