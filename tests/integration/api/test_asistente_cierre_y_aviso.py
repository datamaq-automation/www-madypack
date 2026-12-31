# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_cierre_y_aviso.py
"""Recorrido que califica: qué pasa después del enlace (#517), textos sin promesas y aviso."""

from __future__ import annotations

from pathlib import Path

import pytest
from src.adapters.asistente.gateways.faq_yaml import cargar_textos
from src.infrastructure.composicion.asistente import _textos_vigentes, aviso_del_chat

from tests.integration.api.test_asistente_agent_bot_decisiones import TEXTOS
from tests.integration.api.test_asistente_recorrido_califica import CON_BOT, _ConMotor, _publicado
from tests.integration.api.test_rutas import _ajustes
from tests.unit.asistente.test_recorrido_califica import PEDIDO, _Chat


def _con_enlace() -> _ConMotor:
    mundo = _ConMotor()
    _publicado(mundo, f"2000 {PEDIDO}")
    assert "wa:" in _publicado(mundo, "sí")
    return mundo


def test_despues_del_enlace_no_saluda_ni_vuelve_a_preguntar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(TEXTOS, "califica", "Listo: {dato}.")
    mundo = _con_enlace()
    for texto in ("Juana Ejemplo, prueba@example.com", "gracias", "quiero hablar con un asesor"):
        publicado = _publicado(mundo, texto)
        assert mundo.chat.conversacion.estado == "cierre"
        assert publicado.startswith("Listo: 2000 bolsas") and ":calificado:" in publicado
        assert "¡Hola!" not in publicado and "?" not in publicado


@pytest.mark.parametrize("texto", ["sí", "gracias", "hola", "asdf"])
def test_despues_del_enlace_lo_repite(texto: str) -> None:
    chat = _Chat()
    chat.decir(f"2000 {PEDIDO}", "sí")
    primero = chat.respuesta.dato
    assert chat.decir(texto) == ("califica", "cierre")
    assert chat.respuesta.dato == primero


@pytest.mark.parametrize(
    ("pregunta", "clave"),
    [
        ("¿hacen envíos?", "faq_envios"),
        ("¿cuánto tardan?", "faq_plazos"),
        ("¿cuál es el pedido mínimo?", "faq_pedido_minimo"),
        ("¿de qué material son?", "faq_materiales"),
        ("¿cómo se paga?", "faq_pagos"),
        ("¿dónde están?", "faq_ubicacion"),
    ],
)
def test_despues_del_enlace_las_frecuentes_se_responden(pregunta: str, clave: str) -> None:
    chat = _Chat()
    chat.decir(f"2000 {PEDIDO}", "sí")
    respondida, estado = chat.decir(pregunta)
    assert estado == "cierre"
    assert respondida == clave
    assert chat.respuesta.pendiente is None


def test_con_datos_nuevos_arma_otro_pedido_sin_los_anteriores() -> None:
    chat = _Chat()
    chat.decir(f"2000 {PEDIDO}", "sí")
    assert chat.decir("quiero cotizar 3000 bolsas") == ("preguntar_medida", "pedido")
    slots = chat.conversacion.slots
    assert (slots.cantidad, slots.medida, slots.papel) == (3000, None, None)


def test_el_segundo_pedido_tambien_recibe_enlace() -> None:
    mundo = _con_enlace()
    _publicado(mundo, f"3000 {PEDIDO}")
    assert ":calificado:3000 bolsas · " in _publicado(mundo, "sí")


def test_encendido_logo_y_plazos_no_prometen_respuesta(tmp_path: Path) -> None:
    textos = _textos_vigentes(_ajustes(tmp_path, asistente_califica_habilitado=True, **CON_BOT))
    assert textos["faq_logo"].endswith("con tu logo.")
    assert textos["faq_plazos"].endswith("30 días.")


def test_apagado_no_cambian_los_textos_ni_hay_aviso(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, **CON_BOT)
    textos, originales = _textos_vigentes(ajustes), cargar_textos()
    assert {**textos, "formulario": ""} == {**originales, "formulario": ""}
    assert aviso_del_chat(ajustes) == {}


def test_encendido_la_configuracion_lleva_el_aviso(tmp_path: Path) -> None:
    aviso = aviso_del_chat(_ajustes(tmp_path, asistente_califica_habilitado=True, **CON_BOT))
    assert "no contesta una persona" in aviso["aviso_chat"]
