# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_cantidad_dada.py
"""Un número es cantidad solo si el mensaje la da como tal o responde a esa pregunta (#598)."""

from __future__ import annotations

import pytest

from tests.unit.asistente.test_recorrido_califica import PEDIDO, _Chat

AJENOS = [
    "Estoy en Av. San Martín 2500",
    "la dirección es San Martín al 2500",
    "Calle Belgrano 1450, Córdoba",
    "mi código postal es 1623",
    "CP 1623",
    "B 1623",
    "somos de Ruta 8 km 1500",
    "somos dos",
    "Av. Rivadavia 450",
]


@pytest.mark.parametrize("texto", AJENOS)
def test_una_direccion_o_un_codigo_postal_no_es_la_cantidad(texto: str) -> None:
    chat = _Chat()
    chat.decir(texto)
    assert chat.conversacion.slots.cantidad is None


@pytest.mark.parametrize("texto", ["CP 1623", "calle 9 de julio 1200"])
def test_tampoco_cuando_se_esta_preguntando_la_cantidad(texto: str) -> None:
    chat = _Chat()
    chat.decir(PEDIDO, texto)
    assert chat.conversacion.slots.cantidad is None


@pytest.mark.parametrize(
    ("texto", "cantidad"),
    [
        ("2000", 2000),
        ("2 mil", 2000),
        ("dos mil", 2000),
        ("2.000 bolsas 22x10x30", 2000),
        ("2000 22x10x30 marrón con manija", 2000),
        ("quiero 2000", 2000),
        ("unas 1500 por favor", 1500),
        ("precio de 3000", 3000),
        ("hola, necesito cotizar 2500 bolsas para Av. San Martín 1450", 2500),
    ],
)
def test_lo_que_se_da_como_cantidad_se_toma(texto: str, cantidad: int) -> None:
    chat = _Chat()
    chat.decir(texto)
    assert chat.conversacion.slots.cantidad == cantidad


@pytest.mark.parametrize("texto", ["1500", "serían 1500", "y de esas, 1500", "1500 estaría bien"])
def test_la_respuesta_a_la_pregunta_de_cantidad_se_toma(texto: str) -> None:
    chat = _Chat()
    chat.decir(PEDIDO, texto)
    assert chat.conversacion.slots.cantidad == 1500


def test_dos_cantidades_siguen_pidiendo_aclaracion() -> None:
    chat = _Chat()
    chat.decir("entre 1000 y 2000 bolsas")
    assert chat.conversacion.slots.cantidad is None


COMUNES = [
    "queria unas 3000",
    "quería unas 3000",
    "quiero comprar 2000",
    "me interesan 2000",
    "alrededor de 2000",
    "cerca de 2000",
    "mas o menos 2000",
    "serían como 2000",
    "me gustaría 2000",
    "pensaba en 2000",
    "mínimo 1000",
    "x 2000",
    "2000 con mi logo",
    "2000 para mi negocio",
    "2000 por mes",
    "me llamo Ana, 2000",
    "Hola! Tengo un local. 2000.",
    "2000 medida 22x10x30",
]


@pytest.mark.parametrize("texto", COMUNES)
def test_los_pedidos_comunes_del_primer_mensaje_se_toman(texto: str) -> None:
    chat = _Chat()
    chat.decir(texto)
    assert chat.conversacion.slots.cantidad in (1000, 2000, 3000)


@pytest.mark.parametrize(
    "texto", ["9 de julio 1200", "Belgrano 1450, Córdoba", "vivo en Mitre 800"]
)
def test_un_nombre_de_calle_sin_la_palabra_calle_tampoco_es_1200(texto: str) -> None:
    chat = _Chat()
    chat.decir(texto)
    assert chat.conversacion.slots.cantidad in (None, 9)
