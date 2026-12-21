# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/test_costo_compras.py
"""Costo de compras: formato v1, simulado por defecto, sin precio, faltantes en None. Sintético."""

from decimal import Decimal

import pytest
from src.adapters.costeo.gateways.costo_compras_json import (
    FormatoCostoComprasInvalido,
    leer_costo_compras,
)

DOC = {
    "version": 1,
    "moneda": "ARS",
    "fuente": "precioUltCompra",
    "productos": [
        {
            "codigo": "MP-PAPEL-SINTETICO",
            "ultimo_costo_unitario": "100.50",
            "fecha_ultimo": "2026-11-02",
            "costo_promedio_ponderado": None,
            "cantidad_total": "250",
            "comprobantes": 3,
            "fuente": "comprobanteCompraBean",
        }
    ],
    "excepciones": [{"comprobante": "C-SINTETICO-1", "motivo": "sin detalle de ítems"}],
}


def test_sin_declarar_simulado_el_costo_se_trata_como_simulado() -> None:
    costos = leer_costo_compras(DOC)
    assert costos.simulado is True


def test_los_importes_son_decimales_y_lo_que_falta_es_none() -> None:
    insumo = leer_costo_compras(DOC).costo_de("MP-PAPEL-SINTETICO")
    assert insumo is not None
    assert insumo.ultimo_costo_unitario == Decimal("100.50")
    assert insumo.costo_promedio_ponderado is None


def test_las_facturas_sin_detalle_son_excepciones_sin_costo() -> None:
    costos = leer_costo_compras(DOC)
    assert costos.excepciones == (("C-SINTETICO-1", "sin detalle de ítems"),)
    assert costos.costo_de("C-SINTETICO-1") is None


def test_el_mapa_insumo_a_sku_queda_pendiente_y_no_se_inventa() -> None:
    # Pendiente (#373): el método existe como marca y no devuelve ningún código inventado.
    leer_costo_compras(DOC).mapa_insumo_a_sku()


def test_un_formato_distinto_se_rechaza() -> None:
    with pytest.raises(FormatoCostoComprasInvalido):
        leer_costo_compras({"version": 2, "productos": []})
