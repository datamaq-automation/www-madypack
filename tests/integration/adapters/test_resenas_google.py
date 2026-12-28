# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_resenas_google.py
"""Reseñas desde Places (New) simulado: formato, límites, caché y fallos sin filtrar la clave."""

from __future__ import annotations

import io
import json
import urllib.error
from email.message import Message
from typing import Any

import pytest
from src.adapters.cotizaciones.gateways.resenas.google_places import (
    ClientePlacesHttpGateway,
    ErrorPlaces,
    ResenasGooglePlacesGateway,
    SinResenasGateway,
)
from src.domain.cotizaciones.value_objects import Resenas

CLAVE = "clave-secreta-de-prueba"
LUGAR = "ChIJ-lugar-ficticio_123"


def _resena(
    autor: str = "María G.", texto: str = "Muy buena atención", **extra: Any
) -> dict[str, Any]:
    return {
        "authorAttribution": {"displayName": autor, "photoUri": "https://foto.test/x"},
        "rating": 5,
        "text": {"text": texto, "languageCode": "es"},
        "relativePublishTimeDescription": "hace 2 semanas",
        **extra,
    }


def _lugar(*resenas: dict[str, Any]) -> dict[str, Any]:
    return {
        "rating": 4.8,
        "userRatingCount": 37,
        "googleMapsUri": "https://maps.google.com/?cid=1",
        "reviews": list(resenas),
    }


class _Respuesta(io.BytesIO):
    def __enter__(self) -> _Respuesta:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


class _Abrir:
    def __init__(self, cuerpo: object = None, error: Exception | None = None) -> None:
        self.cuerpo, self.error = cuerpo, error
        self.pedidos: list[tuple[Any, float]] = []

    def __call__(self, pedido: Any, timeout: float) -> _Respuesta:
        self.pedidos.append((pedido, timeout))
        if self.error:
            raise self.error
        return _Respuesta(json.dumps(self.cuerpo).encode())


def _fuente(abrir: _Abrir) -> ClientePlacesHttpGateway:
    return ClientePlacesHttpGateway(CLAVE, LUGAR, timeout=1.5, abrir=abrir)


def test_pide_solo_los_campos_necesarios_con_la_clave_en_la_cabecera() -> None:
    abrir = _Abrir(_lugar())
    _fuente(abrir).detalle()
    pedido, timeout = abrir.pedidos[0]
    assert pedido.full_url == f"https://places.googleapis.com/v1/places/{LUGAR}?languageCode=es"
    assert pedido.get_header("X-goog-api-key") == CLAVE
    assert pedido.get_header("X-goog-fieldmask") == "rating,userRatingCount,googleMapsUri,reviews"
    assert CLAVE not in pedido.full_url
    assert timeout == 1.5


def test_mapea_al_formato_del_contrato_sin_foto() -> None:
    fuente = ResenasGooglePlacesGateway(_fuente(_Abrir(_lugar(_resena()))))
    r = fuente.obtener()
    assert (r.promedio, r.total, r.url) == (4.8, 37, "https://maps.google.com/?cid=1")
    assert [(x.autor, x.estrellas, x.texto, x.fecha) for x in r.resenas] == [
        ("María G.", 5, "Muy buena atención", "hace 2 semanas")
    ]
    assert not hasattr(r.resenas[0], "photoUri")


def test_hasta_tres_resenas_y_descarta_las_sin_autor_o_sin_texto() -> None:
    crudo = _lugar(
        _resena(autor=""),
        _resena(texto="   "),
        _resena("A"),
        _resena("B"),
        _resena("C"),
        _resena("D"),
    )
    r = ResenasGooglePlacesGateway(_fuente(_Abrir(crudo))).obtener()
    assert [x.autor for x in r.resenas] == ["A", "B", "C"]


def test_texto_plano_normalizado_y_acotado() -> None:
    larga = "<b>hola</b>\n\n  mundo " + "x" * 2000
    r = ResenasGooglePlacesGateway(_fuente(_Abrir(_lugar(_resena(texto=larga))))).obtener()
    assert len(r.resenas[0].texto) == 600
    assert r.resenas[0].texto.startswith("<b>hola</b> mundo x")  # el front lo muestra como texto


def test_url_que_no_es_https_se_descarta() -> None:
    crudo = _lugar(_resena())
    crudo["googleMapsUri"] = "javascript:alert(1)"
    assert ResenasGooglePlacesGateway(_fuente(_Abrir(crudo))).obtener().url == ""


def test_cache_de_seis_horas_y_refresco_despues() -> None:
    abrir = _Abrir(_lugar(_resena()))
    hora = [0.0]
    fuente = ResenasGooglePlacesGateway(_fuente(abrir), reloj=lambda: hora[0])
    fuente.obtener()
    hora[0] = 6 * 3600 - 1
    fuente.obtener()
    assert len(abrir.pedidos) == 1
    hora[0] = 6 * 3600 + 1
    fuente.obtener()
    assert len(abrir.pedidos) == 2


def test_ante_un_error_conserva_la_ultima_respuesta_buena() -> None:
    abrir = _Abrir(_lugar(_resena()))
    hora = [0.0]
    fuente = ResenasGooglePlacesGateway(_fuente(abrir), reloj=lambda: hora[0])
    buena = fuente.obtener()
    abrir.error = urllib.error.URLError("caído")
    hora[0] = 7 * 3600
    assert fuente.obtener() == buena
    assert len(abrir.pedidos) == 2
    fuente.obtener()  # dentro de la espera por error: no vuelve a golpear a Google
    assert len(abrir.pedidos) == 2


def test_sin_respuesta_buena_previa_devuelve_la_lista_vacia() -> None:
    abrir = _Abrir(error=TimeoutError())
    assert ResenasGooglePlacesGateway(_fuente(abrir)).obtener() == Resenas.vacia()


def test_respuesta_con_forma_inesperada_no_rompe() -> None:
    assert ResenasGooglePlacesGateway(_fuente(_Abrir(["no", "es", "un", "objeto"]))).obtener() == (
        Resenas.vacia()
    )
    assert (
        ResenasGooglePlacesGateway(_fuente(_Abrir({"reviews": ["x", 3, None]}))).obtener().resenas
        == ()
    )


def test_el_error_no_filtra_la_clave() -> None:
    abrir = _Abrir(error=urllib.error.HTTPError(f"https://x/{CLAVE}", 403, CLAVE, Message(), None))
    with pytest.raises(ErrorPlaces) as info:
        _fuente(abrir).detalle()
    assert CLAVE not in str(info.value) and info.value.__cause__ is None


@pytest.mark.parametrize("lugar", ["", "../../otra/ruta", "a b c d e f g h i j", "corto"])
def test_place_id_con_formato_invalido_se_rechaza(lugar: str) -> None:
    with pytest.raises(ValueError):
        ClientePlacesHttpGateway(CLAVE, lugar)


def test_sin_resenas_devuelve_vacia() -> None:
    assert SinResenasGateway().obtener() == Resenas.vacia()
