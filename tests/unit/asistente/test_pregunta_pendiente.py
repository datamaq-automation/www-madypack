# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_pregunta_pendiente.py
"""Después de contestar otra cosa, el bot repite la pregunta que quedó pendiente (#595)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from src.adapters.asistente.gateways.faq_yaml import cargar_faq
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.entities import texto_de_respuesta
from src.domain.asistente.value_objects import Respuesta

from tests.unit.application.fakes import RelojFijo
from tests.unit.asistente.test_conversar import CotizadorFijo, RepoEnMemoria
from tests.unit.catalogo.vigente import CATALOGO

# Cada paso: lo que hay que decir para llegar y la pregunta que queda pendiente.
PASOS = {
    "cantidad": (("quiero bolsas",), "preguntar_cantidad"),
    "medida": (("2000",), "preguntar_medida"),
    "papel": (("2000 bolsas 22x30",), "preguntar_papel"),
    "manija": (("2000 bolsas blancas 22x30",), "preguntar_manija"),
    "logo": (("2000 bolsas blancas 22x30 con manija",), "preguntar_logo"),
    "confirmacion": (("2000 bolsas blancas 22x30 con manija sin logo",), "confirmar"),
    "que_cambiar": (("2000 bolsas blancas 22x30 con manija sin logo", "no"), "que_cambiar"),
}


def _caso(*previos: str) -> tuple[Conversar, RepoEnMemoria, str, Respuesta]:
    repo = RepoEnMemoria()
    caso = Conversar(
        repo, CotizadorFijo(Decimal("1")), RelojFijo(), catalogo=CATALOGO, faq=cargar_faq()
    )
    turno = caso.iniciar()
    for texto in previos:
        siguiente = caso.mensaje(turno.id, texto)
        assert siguiente is not None
        turno = siguiente
    return caso, repo, turno.id, turno.respuesta


@pytest.mark.parametrize("paso", PASOS)
def test_contesta_y_repite_lo_pendiente_sin_mover_el_pedido(paso: str) -> None:
    previos, clave = PASOS[paso]
    caso, repo, id_, preguntada = _caso(*previos)
    antes = repo.conversaciones[id_]
    for texto, faq in (("¿hacen envíos?", "faq_envios"), ("¿cómo se paga?", "faq_pagos")):
        turno = caso.mensaje(id_, texto)
        assert turno is not None
        respuesta, pendiente = turno.respuesta, turno.respuesta.pendiente
        assert respuesta.clave == faq and pendiente is not None
        assert pendiente.clave == clave
        assert respuesta.opciones == pendiente.opciones
        if paso != "cantidad":  # tras el saludo todavía no se había preguntado la cantidad sola
            assert (pendiente.opciones, pendiente.dato) == (preguntada.opciones, preguntada.dato)
    despues = repo.conversaciones[id_]
    assert (despues.estado, despues.slots, despues.fallos) == (
        antes.estado,
        antes.slots,
        antes.fallos,
    )


def test_la_respuesta_generica_tambien_repite() -> None:
    caso, _, id_, _ = _caso("2000")
    caso._faq = type(caso._faq)([])  # sin preguntas cargadas: responde «pregunta_frecuente»
    turno = caso.mensaje(id_, "¿hacen envíos?")
    assert turno is not None and turno.respuesta.pendiente is not None
    assert (turno.respuesta.clave, turno.respuesta.pendiente.clave) == (
        "pregunta_frecuente",
        "preguntar_medida",
    )


@pytest.mark.parametrize(
    "previos", [(), ("quiero hablar con un asesor",)], ids=["recien-abierto", "derivada"]
)
def test_sin_pregunta_pendiente_solo_contesta(previos: tuple[str, ...]) -> None:
    caso, _, id_, _ = _caso(*previos)
    turno = caso.mensaje(id_, "¿hacen envíos?")
    assert turno is not None and turno.respuesta.pendiente is None


def test_el_texto_une_la_respuesta_y_la_pregunta() -> None:
    textos = {"faq_envios": "Enviamos.", "confirmar": "Tengo {dato}. ¿Confirmás?"}
    respuesta = Respuesta("faq_envios", pendiente=Respuesta("confirmar", dato="2000 bolsas"))
    assert texto_de_respuesta(respuesta, textos) == "Enviamos.\nTengo 2000 bolsas. ¿Confirmás?"
    assert texto_de_respuesta(Respuesta("faq_envios"), textos) == "Enviamos."
    assert texto_de_respuesta(Respuesta("otra"), textos) == ""
