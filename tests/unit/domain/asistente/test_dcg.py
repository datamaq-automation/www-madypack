# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_dcg.py
"""Pruebas de Gramáticas de Cláusulas Definidas (DCG) (#269)."""

from __future__ import annotations

from src.domain.asistente.services.dcg import RasgosPedido, parsear_dcg, unificar_rasgos
from src.domain.asistente.services.dialogo import Lexico
from tests.unit.catalogo.vigente import CATALOGO

LEXICO = Lexico(CATALOGO)


def test_dcg_construye_slots_con_negacion_y_colores() -> None:
    slots = parsear_dcg("quiero 500 bolsas blancas 22x10x30 sin manija con 2 colores", LEXICO)
    assert slots is not None
    assert slots.cantidad == 500
    assert slots.medida == "22 x 10 x 30 cm"
    assert slots.papel == "Kraft blanco"
    assert slots.manija == "Sin manija"
    assert slots.logo == "Con logo"
    assert slots.colores == 2
    assert slots.conflictos == ()


def test_dcg_unifica_negacion_sin_logo_y_detecta_conflictos() -> None:
    slots = parsear_dcg("1000 bolsas marron con manija sin logo", LEXICO)
    assert slots is not None
    assert slots.manija == "Con manija"
    assert slots.logo == "Sin logo"
    conflicto = unificar_rasgos(
        RasgosPedido(manija="Con manija"),
        RasgosPedido(manija="Sin manija"),
    )
    assert "manija" in conflicto.conflictos


def test_dcg_devuelve_none_en_frase_agramatical() -> None:
    assert parsear_dcg("con manija 500", LEXICO) is None
