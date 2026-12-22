# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/excepciones.py
"""Excepciones explícitas declaradas para el Guantelete (tests/test_architecture.py)."""

from __future__ import annotations

from dataclasses import dataclass

_ISSUE_481 = "https://github.com/datamaq-automation/www-madypack/issues/481"
_ISSUE_306 = "https://github.com/datamaq-automation/www-madypack/issues/306"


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
)
