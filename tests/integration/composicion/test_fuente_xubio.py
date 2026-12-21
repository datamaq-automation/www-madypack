# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/composicion/test_fuente_xubio.py
"""Fuente `xubio` de la composición: validación de configuración, caída con motivo, estado y
ausencia del token en cualquier salida. Lista falsa en memoria, sin red ni xubio-api real."""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

import pytest
from src.adapters.cotizaciones.gateways.precios.correspondencia import cargar_correspondencia
from src.adapters.cotizaciones.gateways.precios.precios_xubio import (
    ErrorListaPrecios,
    PreciosXubioGateway,
)
from src.domain.compartido.value_objects import Cantidad
from src.infrastructure.composicion import fuentes_precios as fp

from tests.unit.catalogo.vigente import CATALOGO

TOKEN = "tok-secreto-de-prueba-0123456789"
URL_LOOPBACK = "http://127.0.0.1:8201"


def _env(**extra: str) -> dict[str, str]:
    base = {fp.VARIABLE: "xubio", fp.XUBIO_URL: URL_LOOPBACK, fp.XUBIO_TOKEN: TOKEN}
    return {**base, **extra}


class ClienteFalso:
    def __init__(self, respuesta: Any) -> None:
        self.respuesta = respuesta

    def lista(self, lista_id: int) -> Any:
        if isinstance(self.respuesta, Exception):
            raise self.respuesta
        return self.respuesta


def _lista_completa(precio: float = 100.0) -> dict[str, Any]:
    """Lista falsa con los 88 códigos de la correspondencia versionada."""
    corr = cargar_correspondencia(CATALOGO)
    codigos = [corr.sku(c) for c in CATALOGO.combinaciones()]
    return {"moneda": "ARS", "iva": 21, "items": [{"codigo": c, "precio": precio} for c in codigos]}


def _fuente_con(cliente: ClienteFalso) -> fp.Fuente:
    precios = PreciosXubioGateway(cliente, cargar_correspondencia(CATALOGO), reloj=lambda: 0.0)
    return fp.Fuente("xubio", precios, "xubio", CATALOGO)


def test_con_url_loopback_y_token_la_fuente_es_xubio() -> None:
    fuente = fp.elegir(_env())
    assert fuente.nombre == "xubio"
    assert isinstance(fuente.precios, PreciosXubioGateway)


def test_https_a_un_host_remoto_se_acepta_sin_llamar_a_la_red() -> None:
    fuente = fp.elegir(_env(**{fp.XUBIO_URL: "https://xubio.ejemplo.test"}))
    assert fuente.nombre == "xubio"


@pytest.mark.parametrize(
    "url",
    ["http://xubio.ejemplo.test:8201", "ftp://127.0.0.1", "127.0.0.1:8201", "http://localhost"],
)
def test_una_url_no_permitida_cae_a_sin_precios_con_motivo(url: str) -> None:
    fuente = fp.elegir(_env(**{fp.XUBIO_URL: url}))
    assert fuente.nombre == "sin_precios"
    assert fuente.solicitada == "xubio"
    assert "loopback" in fuente.motivo_de_respaldo


def test_sin_token_cae_a_sin_precios_y_nombra_la_variable() -> None:
    entorno = _env()
    del entorno[fp.XUBIO_TOKEN]
    fuente = fp.elegir(entorno)
    assert fuente.nombre == "sin_precios"
    assert "XUBIO_API_TOKEN" in fuente.motivo_de_respaldo


def test_sin_url_cae_a_sin_precios_y_nombra_la_variable() -> None:
    entorno = _env()
    del entorno[fp.XUBIO_URL]
    fuente = fp.elegir(entorno)
    assert fuente.nombre == "sin_precios"
    assert "XUBIO_API_URL" in fuente.motivo_de_respaldo


@pytest.mark.parametrize("valor", ["0", "9", "rapido"])
def test_un_timeout_fuera_de_rango_cae_a_sin_precios(valor: str) -> None:
    fuente = fp.elegir(_env(**{fp.XUBIO_TIMEOUT: valor}))
    assert fuente.nombre == "sin_precios"
    assert "XUBIO_API_TIMEOUT_SEG" in fuente.motivo_de_respaldo


def test_el_token_no_aparece_en_la_fuente_ni_en_el_resumen_ni_en_el_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG):
        fuente = fp.elegir(_env())
        sin_token = fp.elegir(_env(**{fp.XUBIO_URL: "http://xubio.ejemplo.test"}))
    for texto in (
        repr(fuente),
        str(fuente.resumen()),
        repr(sin_token),
        sin_token.motivo_de_respaldo,
        caplog.text,
    ):
        assert TOKEN not in texto


def test_lista_completa_da_precio_a_las_88_y_consulta_ok() -> None:
    fuente = _fuente_con(ClienteFalso(_lista_completa()))
    datos = fuente.resumen()
    assert datos == {
        "fuente": "xubio",
        "combinaciones_con_valor": 88,
        "combinaciones": 88,
        "consulta": "ok",
    }


def test_un_precio_por_combinacion_sale_del_codigo() -> None:
    fuente = _fuente_con(ClienteFalso(_lista_completa(precio=250.0)))
    primera = next(iter(CATALOGO.combinaciones()))
    assert fuente.precios.precio_unitario(primera, Cantidad(1000)) == Decimal("250")


def test_si_xubio_api_no_responde_el_resumen_lo_dice_sin_precios() -> None:
    fuente = _fuente_con(ClienteFalso(ErrorListaPrecios("timeout")))
    datos = fuente.resumen()
    assert datos["combinaciones_con_valor"] == 0
    assert datos["consulta"] == "sin_respuesta"


def test_una_lista_parcial_cuenta_solo_lo_que_trae() -> None:
    parcial = {"moneda": "ARS", "iva": 21, "items": [{"codigo": "120819M100CML", "precio": 10}]}
    datos = _fuente_con(ClienteFalso(parcial)).resumen()
    assert datos["combinaciones_con_valor"] == 1


def test_sin_iva_definido_no_hay_precios_aunque_la_lista_llegue() -> None:
    sin_iva = {**_lista_completa(), "iva": None}
    datos = _fuente_con(ClienteFalso(sin_iva)).resumen()
    assert datos["combinaciones_con_valor"] == 0
    assert datos["consulta"] == "sin_respuesta"
