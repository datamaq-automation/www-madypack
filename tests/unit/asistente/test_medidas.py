# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_medidas.py
"""Medidas escritas (SPEC 20, etapa 2)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from src.domain.asistente.services.dialogo import PATRON_MEDIDA, leer_medida
from src.domain.asistente.value_objects import MedidaEscrita


def _medidas(texto: str) -> list[str]:
    return [leer_medida(m).texto() for m in PATRON_MEDIDA.finditer(texto)]


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("30x40", ["30 x 40 cm"]),
        ("30 x 40 cm", ["30 x 40 cm"]),
        ("30 por 40", ["30 x 40 cm"]),
        ("30cm x 40cm", ["30 x 40 cm"]),
        ("30*40", ["30 x 40 cm"]),
        ("12,5 x 8 x 19 cm", ["12,5 x 8 x 19 cm"]),
        ("22 x 10 x 30 centimetros", ["22 x 10 x 30 cm"]),
        ("220 x 100 x 300 mm", ["22 x 10 x 30 cm"]),
        ("unas de 30x40 y otras de 22x10x30", ["30 x 40 cm", "22 x 10 x 30 cm"]),
        # Una coma de puntuación no corta la medida; la decimal se conserva (#506).
        ("2000 bolsas de 22 x 10 x 30, kraft marrón", ["22 x 10 x 30 cm"]),
        ("22x10x30,sin logo", ["22 x 10 x 30 cm"]),
        ("30 x 40, sin manija", ["30 x 40 cm"]),
        ("30x40, 22x10x30", ["30 x 40 cm", "22 x 10 x 30 cm"]),
        ("12,5 x 8 x 19, con manija", ["12,5 x 8 x 19 cm"]),
        ("22 x 10 x 30,5", ["22 x 10 x 30,5 cm"]),
    ],
)
def test_lee_medidas(texto: str, esperado: list[str]) -> None:
    assert _medidas(texto) == esperado


@pytest.mark.parametrize("texto", ["500 bolsas", "30 cm", "x 40", "1.000 x mes"])
def test_lo_que_no_es_medida_no_se_lee(texto: str) -> None:
    assert _medidas(texto) == []


def test_las_dimensiones_quedan_en_el_orden_escrito() -> None:
    coincidencia = PATRON_MEDIDA.search("40 x 30")
    assert coincidencia is not None
    assert leer_medida(coincidencia) == MedidaEscrita((Decimal(40), Decimal(30)))
