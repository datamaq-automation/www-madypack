# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_plazos_retencion.py
"""Plazos de retención explícitos (#11): el asistente tiene el suyo y `intentos` no guarda IP."""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from src.domain.cotizaciones.services import sumar_meses
from src.domain.cotizaciones.value_objects import PLAZO_ASISTENTE_MESES, PLAZO_IP

from tests.integration.api.test_asistente import _con_asistente, _iniciar
from tests.integration.api.test_rutas import JSON, _ajustes, _cliente, _envio


def test_el_plazo_del_asistente_es_de_12_meses_y_el_de_la_ip_de_90_dias() -> None:
    assert PLAZO_ASISTENTE_MESES == 12
    assert timedelta(days=90) == PLAZO_IP


def test_la_conversacion_vence_a_los_12_meses_aunque_cambie_el_plazo_de_cotizaciones(
    tmp_path: Path,
) -> None:
    """Antes dependía de RETENCION_COTIZACIONES_MESES: ahora cada plazo es independiente."""
    cliente = _con_asistente(tmp_path, retencion_cotizaciones_meses=6)
    _iniciar(cliente)
    ruta = _ajustes(tmp_path).ruta_base_datos
    with sqlite3.connect(ruta) as con:
        creada, vence = con.execute(
            "SELECT creada_en, retencion_hasta FROM asistente_conversaciones"
        ).fetchone()
    esperado = sumar_meses(datetime.fromisoformat(creada), PLAZO_ASISTENTE_MESES)
    assert datetime.fromisoformat(vence).astimezone(UTC) == esperado


def test_la_tabla_intentos_guarda_solo_hashes_y_nunca_la_ip(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    headers = {**JSON, "X-Forwarded-For": "203.0.113.77"}
    _envio(cliente, headers=headers)
    with sqlite3.connect(ajustes.ruta_base_datos) as con:
        filas = con.execute("SELECT ip_hash, marca FROM intentos").fetchall()
    assert filas
    for ip_hash, marca in filas:
        assert re.fullmatch(r"[0-9a-f]{64}", ip_hash.split("|")[0])  # HMAC-SHA256 hexadecimal
        assert "203.0.113" not in ip_hash and "testclient" not in ip_hash
        assert isinstance(marca, int)
