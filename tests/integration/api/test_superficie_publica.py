# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_superficie_publica.py
"""Superficie pública: ninguna ruta GET responde costos, márgenes ni versiones de precios.

Datos ficticios. Garantía de la superficie pública (ISO 27001): lo que ve el público no trae costos.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from tests.integration.api.test_rutas import _cliente

PROHIBIDAS = re.compile(
    r"costo|margen|tarifa|version_precios|version_capacidad|version_politica|piso|techo", re.I
)


def _claves(dato: Any) -> list[str]:
    if isinstance(dato, dict):
        return [k for v in dato.values() for k in _claves(v)] + list(dato)
    if isinstance(dato, list):
        return [k for v in dato for k in _claves(v)]
    return []


def _rutas_planas(app: Any) -> list[Any]:
    """Las rutas, aplanando los routers incluidos (FastAPI los envuelve en original_router)."""
    planas: list[Any] = []
    for r in app.routes:
        if hasattr(r, "original_router"):
            planas.extend(r.original_router.routes)
        else:
            planas.append(r)
    return planas


def _rutas_get_sin_parametros(app: Any) -> list[str]:
    return sorted(
        {
            r.path
            for r in _rutas_planas(app)
            if getattr(r, "methods", None)
            and "GET" in r.methods
            and "{" not in getattr(r, "path", "")
        }
    )


def test_ninguna_ruta_get_publica_devuelve_costos_ni_margenes(tmp_path: Path) -> None:
    cliente, app, _ = _cliente(tmp_path)
    rutas = _rutas_get_sin_parametros(app)
    assert rutas, "debe haber rutas GET públicas"
    for ruta in rutas:
        respuesta = cliente.get(ruta)
        assert respuesta.status_code < 500, ruta
        try:
            cuerpo = respuesta.json()
        except ValueError:
            continue  # HTML o binario (el frontend): no es JSON, no lleva claves
        prohibidas = [k for k in _claves(cuerpo) if PROHIBIDAS.search(k)]
        assert not prohibidas, f"{ruta} expone claves de costo o margen: {prohibidas}"


@pytest.mark.parametrize("ruta", ["/api/health", "/api/medidas"])
def test_las_rutas_de_datos_publicos_responden_json_sin_costos(tmp_path: Path, ruta: str) -> None:
    cliente, _, _ = _cliente(tmp_path)
    cuerpo = cliente.get(ruta).json()
    assert not [k for k in _claves(cuerpo) if PROHIBIDAS.search(k)]
