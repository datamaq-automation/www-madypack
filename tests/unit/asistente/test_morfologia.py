# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_morfologia.py
"""Raíces (SPEC 20, etapa 2): las formas de una misma palabra coinciden."""

from __future__ import annotations

import pytest
from src.domain.asistente.services.dialogo import raiz


@pytest.mark.parametrize(
    "formas",
    [
        ("bolsa", "bolsas", "bolsita", "bolsitas"),
        ("blanco", "blanca", "blancas", "blanquita"),
        ("manija", "manijas", "manijita"),
        ("papel", "papeles"),
        ("marron", "marrones"),
        ("cordon", "cordones"),
        ("impreso", "impresa", "impresos"),
    ],
)
def test_las_formas_comparten_raiz(formas: tuple[str, ...]) -> None:
    assert len({raiz(f) for f in formas}) == 1


@pytest.mark.parametrize("palabra", ["sin", "con", "asa", "500", "<medida>", ""])
def test_cortas_numeros_y_marcadores_quedan_igual(palabra: str) -> None:
    assert raiz(palabra) == palabra


def test_palabras_distintas_no_se_confunden() -> None:
    assert raiz("bolsa") != raiz("blanca")
    assert raiz("logo") != raiz("lisa")
