# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/adaptadores/test_cliente_gastos_xubio.py
"""Cliente de asientos: ruta AAAAMM, 404 sin dato, 401 sin cuerpo. Respuestas simuladas."""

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


def test_la_ruta_usa_el_id_aaaamm() -> None:
    cliente, urls = _cliente(json.dumps({"externalId": "sint-001"}))
    cliente.asiento("202601")
    assert urls == ["http://replica.local/API/1.1/asientoContableManualBean/202601"]


def test_un_id_que_no_es_aaaamm_falla_antes_de_pedir() -> None:
    cliente, urls = _cliente("{}")
    with pytest.raises(ValueError):
        cliente.asiento("2026-01")
    assert urls == []


def test_un_404_es_sin_dato() -> None:
    cliente, _ = _cliente(_http(404, '{"codigo":"no_encontrado"}'))
    assert cliente.asiento("202601") is None


def test_un_401_es_no_autorizado_sin_mostrar_el_cuerpo() -> None:
    cliente, _ = _cliente(_http(401, '{"codigo":"no_autorizado","mensaje":"secreto"}'))
    with pytest.raises(NoAutorizadoError) as info:
        cliente.asiento("202601")
    assert "secreto" not in str(info.value)


def test_otro_codigo_falla_sin_mostrar_el_cuerpo() -> None:
    cliente, _ = _cliente(_http(500, "cuerpo con datos"))
    with pytest.raises(ErrorGastosXubio) as info:
        cliente.asiento("202601")
    assert "cuerpo con datos" not in str(info.value)


def test_una_respuesta_que_no_es_json_falla() -> None:
    cliente, _ = _cliente("no es json")
    with pytest.raises(ErrorGastosXubio):
        cliente.asiento("202601")
