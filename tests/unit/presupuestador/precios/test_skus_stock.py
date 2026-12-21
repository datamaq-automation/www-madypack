# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_skus_stock.py
"""Tabla de SKU de stock: 28 códigos válidos en v2. Datos de prueba, no reales."""

from src.domain.precios.events import codigo_valido
from src.domain.precios.value_objects import SKUS_STOCK


def test_la_tabla_tiene_28_skus_unicos_y_validos_en_v2() -> None:
    assert len(SKUS_STOCK) == 28 and len(set(SKUS_STOCK)) == 28
    assert all(codigo_valido(sku, 2) for sku in SKUS_STOCK)


def test_120840_no_esta_en_la_tabla_hasta_confirmarlo() -> None:
    assert "120840M100SML" not in SKUS_STOCK and "120840B080SML" not in SKUS_STOCK
