# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_numero_suelto.py
"""Un número que no es claramente una cantidad no tapa la pregunta (#591). Frases sintéticas."""

from __future__ import annotations

from decimal import Decimal

import pytest
from src.adapters.asistente.gateways.faq_yaml import cargar_faq
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.value_objects import Respuesta

from tests.unit.application.fakes import RelojFijo
from tests.unit.asistente.test_conversar import CotizadorFijo, RepoEnMemoria
from tests.unit.catalogo.vigente import CATALOGO


def _responder(*mensajes: str) -> tuple[Respuesta, str, int | None]:
    repo = RepoEnMemoria()
    caso = Conversar(
        repo,
        CotizadorFijo(Decimal("1")),
        RelojFijo(),
        catalogo=CATALOGO,
        faq=cargar_faq(),
    )
    id_ = caso.iniciar().id
    for texto in mensajes:
        turno = caso.mensaje(id_, texto)
    assert turno is not None
    return turno.respuesta, turno.estado, repo.conversaciones[id_].slots.cantidad


@pytest.mark.parametrize(
    ("texto", "clave"),
    [
        ("Prueba cuatro, ignorar: ¿hacen envíos?", "faq_envios"),
        ("somos dos, ¿hacen envíos?", "faq_envios"),
        ("¿entregan en 3 días?", "faq_plazos"),
        ("¿en 15 días me las entregan?", "faq_plazos"),
        ("¿puedo pagar en 3 cuotas?", "faq_pagos"),
        ("estoy en el km 36, ¿hacen envíos?", "faq_envios"),
        ("somos dos, entregan en 3 días?", "faq_plazos"),
    ],
)
@pytest.mark.parametrize("previos", [(), ("quiero bolsas",)], ids=["al-empezar", "en-pedido"])
def test_contesta_el_tema_y_no_guarda_el_numero(
    previos: tuple[str, ...], texto: str, clave: str
) -> None:
    respuesta, estado, cantidad = _responder(*previos, texto)
    assert (respuesta.clave, cantidad) == (clave, None)
    assert estado != "derivada"


def test_con_otros_datos_del_pedido_los_conserva_y_no_deriva() -> None:
    respuesta, estado, cantidad = _responder("tengo 2 locales, tienen kraft blanco?")
    assert (respuesta.clave, estado, cantidad) == ("preguntar_cantidad", "pedido", None)


@pytest.mark.parametrize(
    "texto",
    [
        "quiero 500 bolsas",
        "quiero 500, ¿hacen envíos?",
        "serían unas 500, ¿cuánto demoran?",
        "500 unidades, ¿hacen envíos?",
        "¿hacen envíos de 500 bolsas?",
        "necesitamos 500, ¿hacen envíos?",
        "queremos 500, ¿cuánto demoran?",
        "mandame 500, ¿hacen envíos?",
        "busco 300, ¿hacen envíos?",
        "¿precio de 500 con envío?",
        "¿precio por 500 con envío?",
        "¿cuánto salen 500 con envío?",
        "somos dos",
    ],
)
def test_una_cantidad_clara_o_sin_tema_sigue_derivando_bajo_el_minimo(texto: str) -> None:
    respuesta, estado, _ = _responder(texto)
    assert (respuesta.clave, estado) == ("derivar_bajo_el_minimo", "derivada")


@pytest.mark.parametrize(
    ("mensajes", "cantidad"),
    [
        (("cuatro mil",), 4000),
        (("2000 bolsas, ¿hacen envíos?",), 2000),
        (("quiero bolsas", "3000"), 3000),
    ],
)
def test_las_cantidades_siguen_entrando_al_pedido(mensajes: tuple[str, ...], cantidad: int) -> None:
    respuesta, _, guardada = _responder(*mensajes)
    assert (respuesta.clave, guardada) == ("preguntar_medida", cantidad)


def test_un_numero_solo_cuando_se_pregunto_la_cantidad_sigue_valiendo() -> None:
    respuesta, _, _ = _responder("quiero bolsas", "500")
    assert respuesta.clave == "derivar_bajo_el_minimo"
