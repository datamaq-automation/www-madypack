# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_cliente_xubio_oficial.py
"""Cliente oficial 1.1 (listaPrecioBean): traducción, 404 = sin dato, token fuera de errores.

Datos ficticios: el bean de abajo imita la forma del swagger; ningún precio es real.
"""

import email.message
import io
import json
from typing import Any

import pytest
from src.adapters.cotizaciones.gateways.precios.cliente_xubio_oficial import (
    ClienteXubioOficialGateway,
    traducir_lista_precio_bean,
)
from src.adapters.cotizaciones.gateways.precios.precios_xubio import ErrorListaPrecios

TOKEN = "token-ficticio-no-real"
BEAN = {
    "listaPrecioID": 9101,
    "moneda": {"codigo": "ARS", "id": 1, "nombre": "Pesos Argentinos"},
    "iva": 21,
    "listaPrecioItem": [
        {"codigo": "BOLSA-001", "precio": 100.0, "producto": {"ID": 91001, "codigo": "BOLSA-001"}},
        {"precio": 50.0, "producto": {"ID": 91002, "codigo": "BOLSA-002"}},
        {"codigo": "BOLSA-003", "precio": 0, "producto": {"codigo": "BOLSA-003"}},
        {"codigo": "BOLSA-004"},
    ],
}


class _Respuesta(io.BytesIO):
    def __enter__(self) -> "_Respuesta":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def _abrir_que_devuelve(datos: Any, pedidos: list[Any]) -> Any:
    def abrir(pedido: Any, timeout: float) -> _Respuesta:
        pedidos.append(pedido)
        return _Respuesta(json.dumps(datos).encode("utf-8"))

    return abrir


def test_traduce_el_bean_a_la_forma_normalizada_y_descarta_lo_invalido() -> None:
    pedidos: list[Any] = []
    cliente = ClienteXubioOficialGateway(
        "https://xubio.test", TOKEN, abrir=_abrir_que_devuelve(BEAN, pedidos)
    )
    lista = cliente.lista(9101)
    assert lista == {
        "moneda": "ARS",
        "iva": 21,
        "items": [
            {"codigo": "BOLSA-001", "precio": 100.0},
            {"codigo": "BOLSA-002", "precio": 50.0},
        ],
    }
    assert pedidos[0].full_url == "https://xubio.test/API/1.1/listaPrecioBean/9101"
    assert pedidos[0].get_header("Authorization") == f"Bearer {TOKEN}"


def test_acepta_el_bean_envuelto_en_datos_del_simulador() -> None:
    lista = traducir_lista_precio_bean({"datos": BEAN, "manifiesto": {"version": 1}})
    assert lista["moneda"] == "ARS" and len(lista["items"]) == 2


def test_un_404_es_sin_dato_y_no_precio_cero() -> None:
    def abrir_404(pedido: Any, timeout: float) -> Any:
        import urllib.error

        raise urllib.error.HTTPError(
            pedido.full_url, 404, "no existe", email.message.Message(), None
        )

    cliente = ClienteXubioOficialGateway("https://xubio.test", TOKEN, abrir=abrir_404)
    with pytest.raises(ErrorListaPrecios, match="sin dato"):
        cliente.lista(9101)


def test_el_token_no_aparece_en_el_error_de_red() -> None:
    def abrir_roto(pedido: Any, timeout: float) -> Any:
        raise OSError(f"fallo con {TOKEN}")

    cliente = ClienteXubioOficialGateway("https://xubio.test", TOKEN, abrir=abrir_roto)
    with pytest.raises(ErrorListaPrecios) as error:
        cliente.lista(9101)
    assert TOKEN not in str(error.value)


def test_una_respuesta_que_no_es_un_bean_es_error() -> None:
    with pytest.raises(ErrorListaPrecios):
        traducir_lista_precio_bean(["no", "es", "un", "bean"])


def test_una_respuesta_en_arreglo_toma_la_lista_pedida() -> None:
    # Forma de la réplica (desvío conocido): arreglo de listas. Datos sintéticos.
    bean = [
        {
            "listaPrecioID": 9101,
            "nombre": "Lista sintética",
            "moneda": {"codigo": "ARS"},
            "iva": 21,
            "listaPrecioItem": [],
        },
        {"listaPrecioID": 9102, "nombre": "Otra sintética", "listaPrecioItem": []},
    ]
    traducida = traducir_lista_precio_bean(bean, lista_id=9101)
    assert traducida["moneda"] == "ARS"


def test_un_arreglo_sin_la_lista_pedida_es_sin_dato() -> None:
    with pytest.raises(ErrorListaPrecios, match="sin dato"):
        traducir_lista_precio_bean([{"listaPrecioID": 9102, "listaPrecioItem": []}], lista_id=9101)
