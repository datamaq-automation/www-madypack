# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_stock_xubio.py
"""Saldos de stock desde la réplica: arreglo o paginado, cruce por nombre. Sintético."""

import json
from typing import Any

from src.adapters.precios.gateways.stock_xubio import StockXubioGateway


class _Respuesta:
    def __init__(self, cuerpo: Any) -> None:
        self._cuerpo = json.dumps(cuerpo).encode("utf-8")

    def __enter__(self) -> "_Respuesta":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def read(self) -> bytes:
        return self._cuerpo


def _cliente(cuerpo: Any) -> tuple[StockXubioGateway, list[str]]:
    urls: list[str] = []

    def abrir(pedido: Any, timeout: float) -> Any:
        urls.append(pedido.full_url)
        return _Respuesta(cuerpo)

    return StockXubioGateway("http://replica.local", "token-prueba", abrir=abrir), urls


SALDOS = [
    {"nombre": "MP-PAPEL-SINTETICO", "stock": 120.5, "activo": True},
    {"nombre": "MP-PEGA-SINTETICO", "stock": "no es número", "activo": False},
]


def test_lee_el_arreglo_sin_enviar_filtros() -> None:
    cliente, urls = _cliente(SALDOS)
    assert [s.nombre for s in cliente.saldos()] == ["MP-PAPEL-SINTETICO", "MP-PEGA-SINTETICO"]
    assert urls == ["http://replica.local/API/1.1/productoStock"]


def test_un_stock_no_numerico_queda_none() -> None:
    cliente, _ = _cliente(SALDOS)
    assert cliente.saldos()[1].stock is None
    assert str(cliente.saldos()[0].stock) == "120.5"


def test_acepta_la_forma_paginada() -> None:
    cliente, _ = _cliente({"paginado": {"totalDeRegistros": 2}, "registros": SALDOS})
    assert len(cliente.saldos()) == 2


def test_el_cruce_es_por_nombre_del_lado_cliente() -> None:
    cliente, _ = _cliente(SALDOS)
    encontrado = cliente.por_nombre("MP-PAPEL-SINTETICO")
    assert encontrado is not None and encontrado.activo is True
    assert cliente.por_nombre("NO-EXISTE") is None
