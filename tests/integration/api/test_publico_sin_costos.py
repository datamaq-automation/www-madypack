# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_publico_sin_costos.py
"""Garantía (ISO 27001): ninguna respuesta pública trae costos, márgenes ni la versión interna."""

import json
import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import Any

from tests.integration.api.test_rutas import _cliente, _envio, _id_guardado

VERSION = "costo-mas-margen;base=completo;yaml=0123456789abcdef;cargada=2026-11-29"
PROHIBIDAS = (
    "costo_",
    "margen",
    "mano_de_obra",
    "papel_",
    "pegamento",
    "yaml=",
    "version",
    "cargada=",
)


class PreciosConCostosInternos:
    origen = "costo-mas-margen"
    version = VERSION
    # Campos que existen en el costeo: no deben salir por ninguna respuesta pública.
    costo_variable = Decimal("10")
    costo_estandar = Decimal("12")

    def precio_unitario(self, combinacion: object, cantidad: object) -> Decimal:
        return Decimal("100")


class Configuracion:
    precios = PreciosConCostosInternos()

    def resumen(self) -> dict[str, object]:
        return {"fuente": "costeador_yaml", "combinaciones_con_valor": 80, "combinaciones": 80}


def _claves(datos: Any) -> set[str]:
    """Todas las claves del JSON, a cualquier profundidad."""
    if isinstance(datos, dict):
        return set(datos) | {k for v in datos.values() for k in _claves(v)}
    if isinstance(datos, list):
        return {k for v in datos for k in _claves(v)}
    return set()


def _sin_prohibidas(cuerpo: Any) -> None:
    texto = json.dumps(cuerpo).lower()
    for palabra in PROHIBIDAS:
        assert palabra not in texto, f"la respuesta pública expone '{palabra}'"
    for clave in _claves(cuerpo):
        assert "costo" not in clave.lower() and "margen" not in clave.lower()


def test_el_post_responde_solo_el_valor_y_el_id(tmp_path: Path) -> None:
    cliente, _, _ajustes = _cliente(tmp_path, fuente_precios=Configuracion())
    cuerpo = _envio(cliente, headers={"Accept": "application/json"}).json()
    assert set(cuerpo) == {"ok", "valor_estimado", "id_transaccion"}
    _sin_prohibidas(cuerpo)


def test_la_version_se_guarda_en_la_base_pero_no_sale_al_publico(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path, fuente_precios=Configuracion())
    cuerpo = _envio(cliente, headers={"Accept": "application/json"}).json()
    _sin_prohibidas(cuerpo)
    with sqlite3.connect(ajustes.ruta_base_datos) as con:
        (guardada,) = con.execute(
            "SELECT version_precios FROM cotizaciones WHERE id = ?", (_id_guardado(ajustes),)
        ).fetchone()
    assert guardada == VERSION


def test_salud_no_expone_costos_ni_version(tmp_path: Path) -> None:
    cliente, _, _ = _cliente(tmp_path, fuente_precios=Configuracion())
    _sin_prohibidas(cliente.get("/api/health").json())
