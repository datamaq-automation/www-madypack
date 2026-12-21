# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_enmascarado.py
"""Enmascarado de datos de contacto (SPEC 20, R5)."""

from __future__ import annotations

import pytest
from src.domain.asistente.services.dialogo import MARCA_CORREO, MARCA_TELEFONO, enmascarar


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("escribime a ana@ejemplo.test", f"escribime a {MARCA_CORREO}"),
        ("mi cel es +54 11 5555-0000", f"mi cel es {MARCA_TELEFONO}"),
        (
            "llamame al (011) 4555-0000 o 1155550000",
            f"llamame al {MARCA_TELEFONO} o {MARCA_TELEFONO}",
        ),
        ("ana@ejemplo.test / 11-5555-0000", f"{MARCA_CORREO} / {MARCA_TELEFONO}"),
    ],
)
def test_enmascara_correos_y_telefonos(texto: str, esperado: str) -> None:
    assert enmascarar(texto) == esperado


@pytest.mark.parametrize(
    "texto",
    ["2000 bolsas de 22 x 10 x 30 cm", "10.000.000 de bolsas", "12,5 x 8 x 19", "pedido 1234567"],
)
def test_medidas_y_cantidades_no_se_tocan(texto: str) -> None:
    assert enmascarar(texto) == texto
