# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_respuestas_cortas.py
"""Recorrido que califica sin botones: ver las medidas y contestar sí o no (#598)."""

from __future__ import annotations

import pytest

from tests.unit.asistente.test_recorrido_califica import _Chat
from tests.unit.catalogo.vigente import CATALOGO


def _preguntando_medida() -> _Chat:
    chat = _Chat()
    assert chat.decir("2000") == ("preguntar_medida", "pedido")
    return chat


@pytest.mark.parametrize(
    "texto",
    ["que medidas tienen", "¿cuáles hay?", "no sé", "la chica", "ayuda", "qué tamaños", "no"],
)
def test_en_la_pregunta_de_medida_muestra_las_del_catalogo_y_repite(texto: str) -> None:
    chat = _preguntando_medida()
    assert chat.decir(texto) == ("medidas_disponibles", "pedido")
    assert chat.respuesta.dato == ", ".join(CATALOGO.medidas)
    assert chat.respuesta.pendiente is not None
    assert chat.respuesta.pendiente.clave == "preguntar_medida"
    assert chat.conversacion.slots.medida is None


@pytest.mark.parametrize(
    ("texto", "clave"),
    [("¿hacen envíos?", "faq_envios"), ("¿cómo se paga?", "faq_pagos")],
)
def test_no_tapa_las_preguntas_frecuentes(texto: str, clave: str) -> None:
    assert _preguntando_medida().decir(texto)[0] == clave


def test_quien_pregunta_por_las_medidas_antes_de_tiempo_las_ve() -> None:
    chat = _Chat()
    assert chat.decir("qué medidas tienen")[0] == "medidas_disponibles"


def _preguntando_manija() -> _Chat:
    chat = _preguntando_medida()
    chat.decir("22x30", "blanco")
    assert chat.conversacion.slots.manija is None
    return chat


@pytest.mark.parametrize(
    ("texto", "indice"),
    [("sí", 0), ("si, por favor", 0), ("dale", 0), ("con", 0), ("no", 1), ("sin", 1)],
)
def test_si_y_no_contestan_la_manija(texto: str, indice: int) -> None:
    chat = _preguntando_manija()
    assert chat.decir(texto)[0] == "preguntar_logo"
    assert chat.conversacion.slots.manija == CATALOGO.manijas[indice]


@pytest.mark.parametrize(("texto", "indice"), [("no", 0), ("sin", 0), ("sí", 1), ("con", 1)])
def test_si_y_no_contestan_el_logo(texto: str, indice: int) -> None:
    chat = _preguntando_manija()
    chat.decir("sí")
    assert chat.decir(texto) == ("confirmar", "confirmacion")
    assert chat.conversacion.slots.logo == CATALOGO.logos[indice]


@pytest.mark.parametrize("texto", ["no sé", "si no", "no entiendo"])
def test_lo_que_no_es_un_si_o_un_no_no_elige_por_la_persona(texto: str) -> None:
    chat = _preguntando_manija()
    assert chat.decir(texto)[0] == "sin_entender"
    assert chat.conversacion.slots.manija is None


@pytest.mark.parametrize("texto", ["sí", "no"])
def test_fuera_de_esas_preguntas_no_completa_nada(texto: str) -> None:
    chat = _preguntando_medida()
    chat.decir(texto)
    assert (chat.conversacion.slots.manija, chat.conversacion.slots.logo) == (None, None)
