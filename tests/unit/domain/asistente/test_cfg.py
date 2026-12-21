# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_cfg.py
"""Pruebas del parser Earley CFG y léxico formal (#268)."""

from __future__ import annotations

from src.domain.asistente.services.cfg import gramatica_pedidos, parsear_cfg


def test_parsea_pedido_completo_y_conserva_hojas() -> None:
    tokens = ["quiero", "500", "bolsas", "kraft", "22x10x30", "con", "manija", "y", "logo"]
    arboles = parsear_cfg(tokens)
    assert len(arboles) >= 1
    assert arboles[0].simbolo == "S"
    assert arboles[0].hojas() == tuple(tokens)


def test_parsea_pedido_con_negacion_y_colores() -> None:
    tokens = ["1000", "bolsas", "blancas", "sin", "manija", "con", "2", "colores"]
    arboles = parsear_cfg(tokens, gramatica_pedidos())
    assert len(arboles) >= 1
    assert arboles[0].hojas() == tuple(tokens)


def test_rechaza_secuencia_agramatical() -> None:
    assert parsear_cfg(["con", "manija", "500"]) == ()
    assert parsear_cfg([]) == ()
