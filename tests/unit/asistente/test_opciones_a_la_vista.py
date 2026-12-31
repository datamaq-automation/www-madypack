# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_opciones_a_la_vista.py
"""Toda pregunta que ofrece opciones las muestra en el texto, y contestar con una sirve. En modo
Chatwoot no hay botones: el texto es lo único que ve la persona."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from src.adapters.asistente.gateways.faq_yaml import cargar_textos
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.entities import Conversacion, contestar, texto_de_respuesta
from src.domain.asistente.services.califica import ReglaCalifica
from src.domain.asistente.value_objects import REQUERIDOS, Respuesta, Slots, opciones

from tests.unit.application.fakes import RelojFijo
from tests.unit.asistente.test_conversar import CotizadorFijo, RepoEnMemoria
from tests.unit.catalogo.vigente import CATALOGO

TEXTOS = cargar_textos()
OPCIONES = opciones(CATALOGO)
MEDIDAS = CATALOGO.medidas
# (clave de la respuesta, lo que ofrece)
CON_OPCIONES = [
    *[(f"preguntar_{c}", OPCIONES[c]) for c in REQUERIDOS if OPCIONES[c]],
    *[(f"aclarar_{c}", OPCIONES[c]) for c in ("medida", "papel", "manija", "logo")],
    ("aclarar_medida_fuera_de_catalogo", MEDIDAS),
    ("aclarar_varias_medidas", MEDIDAS),
    ("no_califica_medida", MEDIDAS),
    ("que_cambiar", REQUERIDOS),
]


def _visible(texto: str, ofrecidas: tuple[str, ...]) -> bool:
    return all(opcion.lower() in texto.lower() for opcion in ofrecidas)


@pytest.mark.parametrize(("clave", "ofrecidas"), CON_OPCIONES, ids=[c for c, _ in CON_OPCIONES])
def test_la_respuesta_muestra_sus_opciones(clave: str, ofrecidas: tuple[str, ...]) -> None:
    dato = ", ".join(ofrecidas) if clave == "no_califica_medida" else None
    texto = texto_de_respuesta(Respuesta(clave, ofrecidas, dato), TEXTOS)
    assert texto.startswith(TEXTOS[clave].split("{dato}")[0])
    assert _visible(texto, ofrecidas), texto
    assert texto.count(MEDIDAS[0]) <= 1  # no repite lo que el texto ya lista


@pytest.mark.parametrize("campo", [c for c in REQUERIDOS if OPCIONES[c]])
@pytest.mark.parametrize("clave", ["pregunta_frecuente", "sin_entender", "medidas_disponibles"])
def test_la_pregunta_pendiente_tambien_las_muestra(clave: str, campo: str) -> None:
    antes = REQUERIDOS[: REQUERIDOS.index(campo)]
    valores: dict[str, Any] = {
        "cantidad": 2000,
        **{c: OPCIONES[c][0] for c in antes if c != "cantidad"},
    }
    conv = Conversacion(estado="pedido", slots=Slots(**{c: valores[c] for c in antes}))
    dato = ", ".join(MEDIDAS) if clave == "medidas_disponibles" else None
    texto = texto_de_respuesta(contestar(conv, clave, CATALOGO, dato), TEXTOS)
    assert _visible(texto, OPCIONES[campo]), texto
    assert texto.count(MEDIDAS[0]) <= 1


def test_ninguna_respuesta_del_motor_con_opciones_queda_sin_probar() -> None:
    probadas = {clave for clave, _ in CON_OPCIONES}
    anuncian = {c for c in TEXTOS if c.startswith(("preguntar_", "aclarar_"))}
    assert anuncian - probadas == {"preguntar_cantidad", "aclarar_cantidad", "aclarar_colores"}


@pytest.fixture(params=[None, ReglaCalifica(1000)], ids=["pide-datos", "califica"])
def conversar(request: pytest.FixtureRequest) -> Conversar:
    return Conversar(
        RepoEnMemoria(),
        CotizadorFijo(Decimal("1")),
        RelojFijo(),
        catalogo=CATALOGO,
        regla=request.param,
    )


@pytest.mark.parametrize(
    ("previo", "clave", "ofrecidas", "siguiente"),
    [
        (["5000"], "preguntar_medida", MEDIDAS, "preguntar_papel"),
        (["5000", MEDIDAS[0]], "preguntar_papel", OPCIONES["papel"], "preguntar_manija"),
        (
            ["5000", MEDIDAS[0], "Kraft blanco"],
            "preguntar_manija",
            OPCIONES["manija"],
            "preguntar_logo",
        ),
        (
            ["5000", MEDIDAS[0], "Kraft blanco", "Sin manija"],
            "preguntar_logo",
            OPCIONES["logo"],
            "confirmar",
        ),
    ],
    ids=["medida", "papel", "manija", "logo"],
)
def test_contestar_con_una_opcion_mostrada_avanza(
    conversar: Conversar,
    previo: list[str],
    clave: str,
    ofrecidas: tuple[str, ...],
    siguiente: str,
) -> None:
    for opcion in ofrecidas:
        id_ = conversar.iniciar().id
        turnos = [conversar.mensaje(id_, mensaje) for mensaje in previo]
        assert turnos[-1] is not None and turnos[-1].respuesta.clave == clave
        assert _visible(texto_de_respuesta(turnos[-1].respuesta, TEXTOS), ofrecidas)
        turno = conversar.mensaje(id_, opcion)
        assert turno is not None and turno.respuesta.clave == siguiente, opcion
