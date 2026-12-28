# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_dialogo.py
"""Máquina de estados del diálogo (SPEC 20, etapa 3)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from src.domain.asistente.entities import Conversacion, Paso
from src.domain.asistente.services.dialogo import (
    Lexico,
    clasificar,
    con_precio,
    contacto_recibido,
    extraer,
    normalizar,
    responder,
)
from src.domain.asistente.value_objects import ESTADOS

from tests.unit.catalogo.vigente import CATALOGO, MEDIDAS, PAPELES

LEXICO = Lexico(CATALOGO)
COMPLETO = "2000 bolsas blancas 22x30 con manija sin logo"


def _decir(conv: Conversacion, frase: str) -> Paso:
    texto = normalizar(frase)
    slots = extraer(texto, LEXICO)
    return responder(conv, texto, slots, clasificar(texto, slots), CATALOGO)


def _conversar(*frases: str) -> Paso:
    paso = Paso(Conversacion(), None)  # type: ignore[arg-type]
    for frase in frases:
        paso = _decir(paso.conversacion, frase)
    return paso


def test_el_saludo_no_cuenta_como_fallo() -> None:
    paso = _conversar("hola")
    assert (paso.conversacion.estado, paso.respuesta.clave, paso.conversacion.fallos) == (
        "pedido",
        "saludo",
        0,
    )


def test_pregunta_solo_lo_que_falta_en_orden() -> None:
    claves = [
        _conversar(*frases).respuesta.clave
        for frases in (
            ("quiero bolsas",),
            ("2000 bolsas",),
            ("2000 bolsas 22x30",),
            ("2000 bolsas 22x30", "blancas"),
            ("2000 bolsas 22x30 blancas", "con manija"),
        )
    ]
    assert claves == [
        "saludo",
        "preguntar_medida",
        "preguntar_papel",
        "preguntar_manija",
        "preguntar_logo",
    ]


def test_las_preguntas_ofrecen_las_opciones_del_catalogo() -> None:
    assert _conversar("2000 bolsas").respuesta.opciones == MEDIDAS
    assert _conversar("2000 bolsas 22x30").respuesta.opciones == PAPELES


def test_con_todo_pide_confirmacion_con_el_resumen() -> None:
    paso = _conversar(COMPLETO)
    assert paso.conversacion.estado == "confirmacion"
    assert paso.respuesta.opciones == ("si", "no")
    assert paso.respuesta.dato == (
        "2000 bolsas · Kraft blanco · 22 x 10 x 30 cm · Con manija · Sin logo"
    )


def test_camino_completo_hasta_el_cierre() -> None:
    paso = _conversar(COMPLETO, "si, dale")
    assert (paso.conversacion.estado, paso.respuesta.clave) == ("contacto", "estado_contacto")
    paso = _decir(paso.conversacion, "Ana 11 5555-0000")
    assert (paso.conversacion.estado, paso.respuesta.clave) == ("precio", "calculando_precio")
    paso = con_precio(paso.conversacion, Decimal("123456.78"))
    assert (paso.conversacion.estado, paso.respuesta.clave, paso.respuesta.dato) == (
        "cierre",
        "precio",
        "123456.78",
    )


def test_decir_no_vuelve_al_pedido_y_un_dato_nuevo_corrige() -> None:
    paso = _conversar(COMPLETO, "no")
    assert (paso.conversacion.estado, paso.respuesta.clave) == ("pedido", "que_cambiar")
    paso = _decir(paso.conversacion, "3000")
    assert paso.conversacion.slots.cantidad == 3000
    assert paso.respuesta.clave == "confirmar"


def test_en_la_confirmacion_un_dato_nuevo_reconfirma() -> None:
    paso = _conversar(COMPLETO, "si, pero marrones")
    assert paso.conversacion.slots.papel == "Kraft marrón"
    assert paso.respuesta.clave == "confirmar"


@pytest.mark.parametrize(
    ("frases", "motivo"),
    [
        (("quiero hablar con una persona",), "pedido_del_cliente"),
        (("500 bolsas 30x40",), "fuera_de_catalogo"),
        (("500 bolsas 22x30",), "bajo_el_minimo"),
        (("hola", "asdf", "qwerty"), "no_entiende"),
    ],
)
def test_deriva_con_su_motivo_y_el_resumen(frases: tuple[str, ...], motivo: str) -> None:
    paso = _conversar(*frases)
    assert paso.conversacion.estado == "derivada"
    assert paso.conversacion.motivo_derivacion == motivo
    assert paso.respuesta.clave == f"derivar_{motivo}"


def test_un_mensaje_sin_nada_util_repregunta_con_opciones_antes_de_derivar() -> None:
    paso = _conversar("2000 bolsas", "mmm")
    assert (paso.conversacion.fallos, paso.respuesta.clave) == (1, "preguntar_medida")
    assert paso.respuesta.opciones == MEDIDAS


def test_un_conflicto_se_aclara_con_opciones() -> None:
    paso = _conversar("2000 bolsas marrones y blancas")
    assert paso.respuesta.clave == "aclarar_papel"
    assert paso.respuesta.opciones == PAPELES


def test_pregunta_frecuente_sin_datos_no_cambia_el_estado() -> None:
    previo = _conversar("2000 bolsas").conversacion
    paso = _decir(previo, "hacen envios?")
    assert paso.conversacion == previo
    assert (paso.respuesta.clave, paso.respuesta.dato) == ("pregunta_frecuente", "envios")


def test_sin_precio_deriva() -> None:
    paso = _conversar(COMPLETO, "si", "Ana ana@ejemplo.test")
    paso = con_precio(paso.conversacion, None)
    assert paso.conversacion.motivo_derivacion == "sin_precio"


def test_una_conversacion_derivada_acepta_el_contacto() -> None:
    derivada = _conversar("quiero hablar con alguien").conversacion
    assert contacto_recibido(derivada).conversacion.estado == "cierre"


def test_en_estados_finales_no_se_avanza() -> None:
    derivada = _conversar("quiero hablar con alguien").conversacion
    paso = _decir(derivada, COMPLETO)
    assert paso.conversacion == derivada
    assert paso.respuesta.clave == "estado_derivada"


def test_operaciones_fuera_de_su_estado_fallan() -> None:
    with pytest.raises(ValueError):
        con_precio(Conversacion(), Decimal(1))
    with pytest.raises(ValueError):
        contacto_recibido(Conversacion())


def test_los_estados_declarados_son_los_usados() -> None:
    assert ESTADOS[0] == Conversacion().estado
    assert "derivada" in ESTADOS and "cierre" in ESTADOS
