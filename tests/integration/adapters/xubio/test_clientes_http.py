# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/xubio/test_clientes_http.py
"""Clientes de la réplica por ClientesGateway: filtro por cuit, paginado y errores. Sintético."""

import io
import json
import urllib.error
from typing import Any

import pytest
from src.adapters.cotizaciones.gateways.xubio.clientes_http import (
    ClientesXubioHttpGateway,
    ErrorClientesXubio,
)
from src.domain.cotizaciones.entities import Cliente


class _Respuesta:
    def __init__(self, cuerpo: dict[str, Any]) -> None:
        self._cuerpo = json.dumps(cuerpo).encode("utf-8")

    def __enter__(self) -> "_Respuesta":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def read(self) -> bytes:
        return self._cuerpo


def _pagina(registros: list[dict[str, Any]], total: int) -> dict[str, Any]:
    return {
        "paginado": {
            "registrosDevueltos": len(registros),
            "limitePorPagina": 2,
            "totalDeRegistros": total,
        },
        "registros": registros,
    }


def _cliente_con_paginas(
    paginas: list[dict[str, Any]],
) -> tuple[ClientesXubioHttpGateway, list[str]]:
    urls: list[str] = []
    cola = list(paginas)

    def abrir(pedido: Any, timeout: float) -> Any:
        urls.append(pedido.full_url)
        return _Respuesta(cola.pop(0))

    return ClientesXubioHttpGateway(
        "http://replica.local", "token-prueba", limite=2, abrir=abrir
    ), urls


def test_encuentra_el_cliente_por_cuit_y_devuelve_su_id() -> None:
    cliente, urls = _cliente_con_paginas(
        [
            _pagina([{"cliente_id": 7, "cuit": "20-11111111-1", "nombre": "Ejemplo sintético"}], 1),
        ]
    )
    assert cliente.buscar("20-11111111-1") == "7"
    assert urls[0].startswith("http://replica.local/v2/clienteBean?")


def test_sigue_paginando_hasta_encontrarlo() -> None:
    cliente, urls = _cliente_con_paginas(
        [
            _pagina(
                [
                    {"cliente_id": 1, "cuit": "20-00000000-0"},
                    {"cliente_id": 2, "cuit": "20-00000000-1"},
                ],
                3,
            ),
            _pagina([{"cliente_id": 3, "cuit": "20-22222222-2"}], 3),
        ]
    )
    assert cliente.buscar("20-22222222-2") == "3"
    assert len(urls) == 2


def test_sin_coincidencia_es_none_y_no_inventa_cliente() -> None:
    cliente, _ = _cliente_con_paginas([_pagina([], 0)])
    assert cliente.buscar("20-99999999-9") is None


def test_el_alta_no_esta_implementada_y_lo_dice() -> None:
    cliente, _ = _cliente_con_paginas([])
    with pytest.raises(ErrorClientesXubio, match="alta"):
        cliente.crear(Cliente("Ejemplo", "20-11111111-1"))


def test_un_401_no_muestra_el_token() -> None:
    def abrir(pedido: Any, timeout: float) -> Any:
        error = urllib.error.HTTPError("http://x", 401, "m", {}, io.BytesIO(b"{}"))  # type: ignore[arg-type]
        raise error

    cliente = ClientesXubioHttpGateway("http://replica.local", "token-secreto", abrir=abrir)
    with pytest.raises(ErrorClientesXubio) as info:
        cliente.buscar("20-11111111-1")
    assert "token-secreto" not in str(info.value)
    assert "XUBIO_API_TOKEN" in str(info.value)
