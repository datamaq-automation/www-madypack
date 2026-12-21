# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_ir_booleano.py
"""Pruebas del modelo de claves booleanas con índice invertido (#273)."""

from __future__ import annotations

import pytest
from src.domain.asistente.services.ir_booleano import DocumentoIR, IndiceBooleano, a_posfija


def _indice_ejemplo() -> IndiceBooleano:
    docs = [
        DocumentoIR("d1", "Bolsas kraft con manija retorcida"),
        DocumentoIR("d2", "Bolsas blancas sin manija para delivery"),
        DocumentoIR("d3", "Bolsas kraft sin manija con logo"),
        DocumentoIR("d4", "Envios a todo el pais en 7 dias"),
    ]
    return IndiceBooleano.construir(docs)


def test_busqueda_booleana_con_and_or_not_y_parentesis() -> None:
    idx = _indice_ejemplo()
    assert idx.buscar("kraft AND manija") == ("d1", "d3")
    assert idx.buscar("kraft AND NOT logo") == ("d1",)
    assert idx.buscar("(blancas OR envios) AND NOT logo") == ("d2", "d4")
    assert idx.buscar("") == ()


def test_shunting_yard_respeta_precedencia() -> None:
    assert a_posfija("a OR b AND NOT c") == ("a", "b", "c", "NOT", "AND", "OR")


def test_consultas_invalidas_lanzan_error() -> None:
    idx = _indice_ejemplo()
    with pytest.raises(ValueError, match="paréntesis"):
        idx.buscar("(kraft AND manija")
    with pytest.raises(ValueError, match="operando"):
        idx.buscar("kraft AND")
    with pytest.raises(ValueError, match="mal formada"):
        idx.buscar("kraft manija")
