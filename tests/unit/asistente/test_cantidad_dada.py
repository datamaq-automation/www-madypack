# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_cantidad_dada.py
"""Un número es la cantidad salvo que claramente sea otra cosa (#598)."""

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
    "Av. Rivadavia 450",
    "estoy en el kilómetro 1500",
    "desde 2015 fabricamos",
    "abrimos en marzo de 2027",
    "mi teléfono es 4555",
    "necesito de 30 cm",
    "tengo 5000 pesos",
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
    "texto",
    ["unas 2000 mensuales", "arrancamos con 1000", "creo que 2000", "calle Mitre 500, serían 2000"],
)
def test_sin_una_senal_clara_el_numero_es_la_cantidad(texto: str) -> None:
    chat = _Chat()
    chat.decir(texto)
    assert chat.conversacion.slots.cantidad in (1000, 2000)


SUELTAS = [
    "este año vamos a usar 2000",
    "por año usamos 5000",
    "en diciembre usamos 3000",
    "para mayo unas 2000",
    "desde 1000",
    "bolsas para el celular 2000",
    "q 2000",
    "para envío a domicilio 2000",
]


@pytest.mark.parametrize("texto", SUELTAS)
def test_una_palabra_suelta_en_la_frase_no_descarta_la_cantidad(texto: str) -> None:
    chat = _Chat()
    chat.decir(texto)
    assert chat.conversacion.slots.cantidad in (1000, 2000, 3000, 5000)
