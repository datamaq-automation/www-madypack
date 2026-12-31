# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_enlace_formulario.py
"""Recorrido que califica: cuándo se ofrece el formulario del sitio y con qué dirección (#598)."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError
from src.domain.asistente.entities import texto_de_respuesta
from src.infrastructure.composicion.asistente import _textos_vigentes

from tests.integration.api.test_asistente_recorrido_califica import CON_BOT
from tests.integration.api.test_rutas import _ajustes
from tests.unit.asistente.test_recorrido_califica import PEDIDO, _Chat


def _con_medida_pendiente() -> _Chat:
    chat = _Chat()
    chat.decir("2000")
    return chat


@pytest.mark.parametrize("texto", ["2000 bolsas 50x60", "quiero hablar con un asesor"])
def test_se_ofrece_a_quien_pide_persona_u_otra_medida(texto: str) -> None:
    chat = _Chat()
    chat.decir(texto)
    assert chat.respuesta.formulario


@pytest.mark.parametrize("texto", [f"999 {PEDIDO}", f"2000 {PEDIDO}", "hola"])
def test_no_se_ofrece_bajo_el_minimo_ni_a_quien_sigue_el_recorrido(texto: str) -> None:
    chat = _Chat()
    chat.decir(texto)
    assert not chat.respuesta.formulario


def test_quien_califica_recibe_solo_el_whatsapp() -> None:
    chat = _Chat()
    chat.decir(f"2000 {PEDIDO}", "sí")
    assert chat.respuesta.clave == "califica" and not chat.respuesta.formulario


@pytest.mark.parametrize("texto", ["asdf", "no sé"])
def test_se_ofrece_a_la_segunda_vez_que_no_se_entiende(texto: str) -> None:
    chat = _con_medida_pendiente()
    chat.decir(texto)
    assert not chat.respuesta.formulario
    chat.decir(texto)
    assert chat.respuesta.formulario
    assert chat.conversacion.estado == "pedido"


def test_preguntar_por_las_medidas_no_cuenta_como_no_entendido() -> None:
    chat = _con_medida_pendiente()
    chat.decir("qué medidas tienen", "qué medidas tienen", "cuáles son las medidas")
    assert not chat.respuesta.formulario


def test_no_se_guarda_lo_que_no_se_entendio() -> None:
    chat = _con_medida_pendiente()
    chat.decir("asdf", "asdf", "asdf")
    assert chat.repo.no_entendidos == []


def test_el_enlace_va_solo_en_su_linea_antes_de_la_pregunta(tmp_path: Path) -> None:
    ajustes = _ajustes(
        tmp_path,
        asistente_califica_habilitado=True,
        asistente_url_sitio="https://prueba.ejemplo.test/",
        **CON_BOT,
    )
    chat = _Chat()
    chat.decir("2000", "quiero hablar con un asesor")
    lineas = texto_de_respuesta(chat.respuesta, _textos_vigentes(ajustes)).split("\n")
    assert lineas[-3] == "https://prueba.ejemplo.test/#cotizar"  # después: pregunta y medidas
    assert "medida" in lineas[-2]


def test_por_defecto_es_produccion_y_vacia_no_se_ofrece(tmp_path: Path) -> None:
    assert "https://madypack.com.ar/#cotizar" in _textos_vigentes(_ajustes(tmp_path))["formulario"]
    assert _textos_vigentes(_ajustes(tmp_path, asistente_url_sitio=""))["formulario"] == ""


def test_la_direccion_tiene_que_ser_https(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="ASISTENTE_URL_SITIO"):
        _ajustes(tmp_path, asistente_url_sitio="http://prueba.ejemplo.test")
