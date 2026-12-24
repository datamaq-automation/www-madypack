# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/adaptadores/test_cliente_gastos_xubio.py
"""Cliente de asientos: colección, 200 vacío, 404 y 401 sin cuerpo. Respuestas simuladas."""

import email.message
import io
import json
import urllib.error
from typing import Any

import pytest
from src.adapters.costeo.gateways.gastos_xubio import (
    ClienteAsientosXubioGateway,
    ErrorGastosXubio,
    NoAutorizadoError,
)


class _Respuesta:
    def __init__(self, cuerpo: str) -> None:
        self._cuerpo = cuerpo.encode("utf-8")

    def __enter__(self) -> "_Respuesta":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def read(self) -> bytes:
        return self._cuerpo


def _http(codigo: int, cuerpo: str = "{}") -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        "http://x", codigo, "m", email.message.Message(), io.BytesIO(cuerpo.encode("utf-8"))
    )


def _cliente(respuesta: Any) -> tuple[ClienteAsientosXubioGateway, list[str]]:
    urls: list[str] = []

    def abrir(pedido: Any, timeout: float) -> Any:
        urls.append(pedido.full_url)
        if isinstance(respuesta, Exception):
            raise respuesta
        return _Respuesta(respuesta)

    return ClienteAsientosXubioGateway("http://replica.local", "token-prueba", abrir=abrir), urls


def test_pide_la_coleccion_sin_id() -> None:
    cliente, urls = _cliente(json.dumps([{"externalId": "sint-001"}]))
    assert cliente.asientos() == [{"externalId": "sint-001"}]
    assert urls == ["http://replica.local/API/1.1/asientoContableManualBean"]


def test_acepta_un_objeto_unico_ademas_del_arreglo() -> None:
    cliente, _ = _cliente(json.dumps({"externalId": "sint-001"}))
    assert cliente.asientos() == [{"externalId": "sint-001"}]


def test_un_200_sin_asientos_es_una_lista_vacia() -> None:
    cliente, _ = _cliente("[]")
    assert cliente.asientos() == []


def test_un_404_es_un_error_y_no_un_mes_sin_gastos() -> None:
    cliente, _ = _cliente(_http(404, '{"codigo":"no_encontrado"}'))
    with pytest.raises(ErrorGastosXubio, match="404"):
        cliente.asientos()


@pytest.mark.parametrize("cuerpo", ['"texto"', "[1]", "null"])
def test_una_respuesta_con_otra_forma_falla(cuerpo: str) -> None:
    cliente, _ = _cliente(cuerpo)
    with pytest.raises(ErrorGastosXubio, match="inesperada"):
        cliente.asientos()


def test_un_401_es_no_autorizado_sin_mostrar_el_cuerpo() -> None:
    cliente, _ = _cliente(_http(401, '{"codigo":"no_autorizado","mensaje":"secreto"}'))
    with pytest.raises(NoAutorizadoError) as info:
        cliente.asientos()
    assert "secreto" not in str(info.value)


def test_otro_codigo_falla_sin_mostrar_el_cuerpo() -> None:
    cliente, _ = _cliente(_http(500, "cuerpo con datos"))
    with pytest.raises(ErrorGastosXubio) as info:
        cliente.asientos()
    assert "cuerpo con datos" not in str(info.value)


def test_una_respuesta_que_no_es_json_falla() -> None:
    cliente, _ = _cliente("no es json")
    with pytest.raises(ErrorGastosXubio):
        cliente.asientos()
