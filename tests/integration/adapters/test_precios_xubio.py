# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_precios_xubio.py
"""PreciosXubioGateway y su cliente HTTP, contra un xubio-api simulado (sin red)."""

import io
import json
import urllib.error
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

import pytest
from src.adapters.cotizaciones.gateways.precios.correspondencia import CorrespondenciaGateway
from src.adapters.cotizaciones.gateways.precios.precios_xubio import (
    ClienteXubioHttpGateway,
    ErrorListaPrecios,
    PreciosXubioGateway,
)
from src.domain.compartido.value_objects import Cantidad
from src.domain.cotizaciones.ports import FuentePreciosGateway

from tests.unit.catalogo.vigente import CATALOGO

A, B = list(CATALOGO.combinaciones())[:2]
LISTA = {
    "moneda": "ARS",
    "iva": 21,
    "items": [
        {"codigo": "BOLSA-001", "precio": 120.5},
        {"codigo": "BOLSA-002", "precio": None},
        {"codigo": "BOLSA-003", "precio": 0},
    ],
}


class ClienteFalso:
    def __init__(self, lista: Mapping[str, Any] | Exception) -> None:
        self.lista_respuesta = lista
        self.llamadas: list[int] = []

    def lista(self, lista_id: int) -> Mapping[str, Any]:
        self.llamadas.append(lista_id)
        if isinstance(self.lista_respuesta, Exception):
            raise self.lista_respuesta
        return self.lista_respuesta


class Reloj:
    ahora = 0.0

    def __call__(self) -> float:
        return self.ahora


def _fuente(
    cliente: ClienteFalso, reloj: Reloj, codigos: dict[Any, Any] | None = None
) -> PreciosXubioGateway:
    mapa = codigos if codigos is not None else {A: "BOLSA-001", B: "BOLSA-002"}
    corr = CorrespondenciaGateway(5, mapa, skus=mapa)
    return PreciosXubioGateway(cliente, corr, ttl=300, ttl_error=30, reloj=reloj)


def test_devuelve_el_precio_decimal_de_la_lista_y_cumple_el_puerto() -> None:
    fuente: FuentePreciosGateway = _fuente(ClienteFalso(LISTA), Reloj())
    assert fuente.precio_unitario(A, Cantidad(1000)) == Decimal("120.5")
    assert fuente.origen == "xubio"


def test_sin_codigo_asignado_o_sin_precio_devuelve_none() -> None:
    fuente = _fuente(ClienteFalso(LISTA), Reloj(), {A: None, B: "BOLSA-002"})
    assert fuente.precio_unitario(A, Cantidad(1)) is None
    assert fuente.precio_unitario(B, Cantidad(1)) is None  # precio null
    assert (
        _fuente(ClienteFalso(LISTA), Reloj(), {A: "BOLSA-003"}).precio_unitario(A, Cantidad(1))
        is None
    )
    assert (
        _fuente(ClienteFalso(LISTA), Reloj(), {A: "BOLSA-099"}).precio_unitario(A, Cantidad(1))
        is None
    )


def test_busca_por_codigo_y_no_por_id_numerico() -> None:
    lista = {
        "moneda": "ARS",
        "iva": 21,
        "items": [{"producto_id": 120, "codigo": "BOLSA-001", "precio": 50}],
    }
    fuente = _fuente(ClienteFalso(lista), Reloj())
    assert fuente.precio_unitario(A, Cantidad(1)) == Decimal("50")


def test_sin_iva_definido_la_lista_no_se_usa() -> None:
    fuente = _fuente(ClienteFalso({**LISTA, "iva": None}), Reloj())
    assert fuente.precio_unitario(A, Cantidad(1)) is None
    assert fuente.estado() == "sin_respuesta"


def test_cachea_la_lista_y_la_vuelve_a_pedir_al_vencer() -> None:
    cliente, reloj = ClienteFalso(LISTA), Reloj()
    fuente = _fuente(cliente, reloj)
    fuente.precio_unitario(A, Cantidad(1))
    fuente.precio_unitario(A, Cantidad(2))
    assert cliente.llamadas == [5]
    reloj.ahora = 301
    fuente.precio_unitario(A, Cantidad(1))
    assert cliente.llamadas == [5, 5]


def test_si_xubio_api_falla_devuelve_none_y_no_insiste_hasta_el_ttl_de_error() -> None:
    cliente, reloj = ClienteFalso(ErrorListaPrecios("timeout")), Reloj()
    fuente = _fuente(cliente, reloj)
    assert fuente.precio_unitario(A, Cantidad(1)) is None
    assert fuente.precio_unitario(A, Cantidad(1)) is None
    assert cliente.llamadas == [5]
    reloj.ahora = 31
    fuente.precio_unitario(A, Cantidad(1))
    assert cliente.llamadas == [5, 5]


def test_si_falla_despues_de_una_lectura_buena_conserva_los_precios() -> None:
    cliente, reloj = ClienteFalso(LISTA), Reloj()
    fuente = _fuente(cliente, reloj)
    fuente.precio_unitario(A, Cantidad(1))
    cliente.lista_respuesta = ErrorListaPrecios("caída")
    reloj.ahora = 400
    assert fuente.precio_unitario(A, Cantidad(1)) == Decimal("120.5")


def test_el_estado_refleja_la_ultima_consulta() -> None:
    cliente, reloj = ClienteFalso(LISTA), Reloj()
    fuente = _fuente(cliente, reloj)
    assert fuente.estado() == "pendiente"
    fuente.precio_unitario(A, Cantidad(1))
    assert fuente.estado() == "ok"
    cliente.lista_respuesta = ErrorListaPrecios("caída")
    reloj.ahora = 301
    fuente.precio_unitario(A, Cantidad(1))
    assert fuente.estado() == "sin_respuesta"


def test_sin_lista_precio_id_el_estado_lo_dice() -> None:
    fuente = PreciosXubioGateway(
        ClienteFalso(LISTA),
        CorrespondenciaGateway(None, {A: "BOLSA-001"}, skus={A: "BOLSA-001"}),
        reloj=Reloj(),
    )
    fuente.precio_unitario(A, Cantidad(1))
    assert fuente.estado() == "sin_lista_precio"


def test_moneda_distinta_de_ars_no_da_precio() -> None:
    fuente = _fuente(ClienteFalso({**LISTA, "moneda": "USD"}), Reloj())
    assert fuente.precio_unitario(A, Cantidad(1)) is None


def test_sin_lista_precio_id_no_consulta() -> None:
    cliente = ClienteFalso(LISTA)
    fuente = PreciosXubioGateway(
        cliente,
        CorrespondenciaGateway(None, {A: "BOLSA-001"}, skus={A: "BOLSA-001"}),
        reloj=Reloj(),
    )
    assert fuente.precio_unitario(A, Cantidad(1)) is None
    assert cliente.llamadas == []


class Respuesta(io.BytesIO):
    def __enter__(self) -> "Respuesta":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def test_cliente_http_pide_la_lista_con_bearer_y_timeout() -> None:
    vistos: dict[str, Any] = {}

    def abrir(pedido: Any, timeout: float) -> Respuesta:
        vistos.update(url=pedido.full_url, auth=pedido.get_header("Authorization"), t=timeout)
        return Respuesta(json.dumps(LISTA).encode())

    cliente = ClienteXubioHttpGateway("http://127.0.0.1:8201/", "tok", timeout=1.5, abrir=abrir)
    assert cliente.lista(5) == LISTA
    assert vistos == {
        "url": "http://127.0.0.1:8201/v1/listas-precio/5",
        "auth": "Bearer tok",
        "t": 1.5,
    }


@pytest.mark.parametrize(
    "respuesta", [urllib.error.URLError("caído"), TimeoutError(), ValueError()]
)
def test_cliente_http_convierte_cualquier_fallo_sin_filtrar_el_token(respuesta: Exception) -> None:
    def abrir(pedido: Any, timeout: float) -> Respuesta:
        raise respuesta

    with pytest.raises(ErrorListaPrecios) as info:
        ClienteXubioHttpGateway("http://x", "secreto-123", abrir=abrir).lista(1)
    assert "secreto-123" not in str(info.value)


def test_cliente_http_rechaza_una_respuesta_que_no_es_objeto() -> None:
    def abrir(pedido: Any, timeout: float) -> Respuesta:
        return Respuesta(b"[1]")

    with pytest.raises(ErrorListaPrecios):
        ClienteXubioHttpGateway("http://x", "t", abrir=abrir).lista(1)
