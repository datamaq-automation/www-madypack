# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_precio_valido.py
"""R11 (SGI): un precio que sale del motor solo se muestra si es utilizable. Valores sintéticos."""

from __future__ import annotations

from decimal import Decimal

import pytest
from src.domain.precios.services import precio_de_centavos, precio_valido


@pytest.mark.parametrize("precio", ["0", "-0.01", "-5", "NaN", "sNaN", "Infinity", "1.005"])
def test_precio_no_utilizable(precio: str) -> None:
    assert not precio_de_centavos(Decimal(precio))


@pytest.mark.parametrize("precio", ["0.01", "1.50", "2", "1E+2"])
def test_precio_en_centavos_y_positivo(precio: str) -> None:
    assert precio_de_centavos(Decimal(precio))


def test_precio_no_puede_quedar_debajo_del_costo_base() -> None:
    assert precio_valido(Decimal("10.00"), Decimal("10"))
    assert precio_valido(Decimal("0.53"), Decimal("0.3726"))  # piso 0.37 a centavos
    assert not precio_valido(Decimal("9.99"), Decimal("10"))
    assert not precio_valido(Decimal("0.36"), Decimal("0.3726"))
