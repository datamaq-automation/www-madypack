# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_recorrido_califica.py
"""El Agent Bot da el WhatsApp solo a quien califica, y el ajuste viene apagado (#598)."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from src.adapters.asistente.gateways.faq_yaml import cargar_textos
from src.application.cotizaciones.mappers.mensajes import WHATSAPP_MENSAJE
from src.infrastructure.composicion.asistente import (
    _enlace_whatsapp_ventas,
    _politica_whatsapp,
    _regla_califica,
)

from tests.integration.api.test_asistente_agent_bot_decisiones import _Mundo, _visitante
from tests.integration.api.test_rutas import _ajustes
from tests.unit.asistente.test_recorrido_califica import PEDIDO, _Chat


class _ConMotor(_Mundo):
    """El motor es el real; Chatwoot y la bandeja, de mentira."""

    def __init__(self) -> None:
        super().__init__()
        self.chat = _Chat()
        self.sesion = self.chat.id

    def estado_actual(self, sesion: str) -> str | None:
        return self.chat.caso.estado_actual(sesion)

    def mensaje(self, sesion: str, texto: str) -> Any:
        return self.chat.caso.mensaje(sesion, texto)


def _publicado(mundo: _ConMotor, texto: str) -> str:
    diario = mundo.recibir(_visitante(texto), frozenset({"calificado"}))[2]
    return "\n".join(paso[2] for paso in diario if paso[0] == "responder")


def test_el_enlace_real_lleva_el_pedido_solo_cuando_hay_resumen() -> None:
    con = parse_qs(urlsplit(_enlace_whatsapp_ventas("7", "calificado", "2000 bolsas")).query)
    sin = parse_qs(urlsplit(_enlace_whatsapp_ventas("7", "sin_precio")).query)
    assert con["text"] == ["¡Hola! Hablé con MadyBot: 2000 bolsas (ref. MadyBot 7)"]
    assert sin["text"] == [f"{WHATSAPP_MENSAJE} (ref. MadyBot 7)"]
    assert (con["utm_source"], con["utm_content"]) == (["madybot"], ["calificado"])


def test_quien_califica_recibe_el_enlace() -> None:
    mundo = _ConMotor()
    assert "wa:" not in _publicado(mundo, f"2000 {PEDIDO}")
    assert ":calificado:2000 bolsas · " in _publicado(mundo, "sí")


@pytest.mark.parametrize(
    "texto", [f"999 {PEDIDO}", "2000 bolsas 50x60", "quiero hablar con un asesor", "asdf"]
)
def test_quien_no_califica_no_recibe_enlace(texto: str) -> None:
    mundo = _ConMotor()
    assert "wa:" not in _publicado(mundo, texto)


def test_los_textos_del_recorrido_existen_y_no_prometen_atencion() -> None:
    textos = cargar_textos()
    for clave in (
        "califica",
        "no_califica_minimo",
        "no_califica_medida",
        "sin_asesor",
        "sin_entender",
        "califica_limite",
    ):
        assert textos[clave] and "se va a comunicar" not in textos[clave]


CON_BOT = {
    "chatwoot_agent_bot_secret": "s",
    "chatwoot_url": "https://chat.ejemplo.test",
    "chatwoot_inbox_id": "bandeja-de-prueba",
}


def test_apagado_por_defecto(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, es_whatsapp=False, **CON_BOT)
    assert _regla_califica(ajustes) is None
    assert "calificado" not in _politica_whatsapp(ajustes).motivos


def test_encendido_solo_da_enlace_a_quien_califica(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, asistente_califica_habilitado=True, **CON_BOT)
    regla = _regla_califica(ajustes)
    assert regla is not None and (regla.minimo, regla.solo_catalogo) == (1000, True)
    assert _politica_whatsapp(ajustes).motivos == frozenset({"calificado"})


@pytest.mark.parametrize("falta", CON_BOT)
def test_sin_agent_bot_o_sin_bandeja_no_se_activa(tmp_path: Path, falta: str) -> None:
    ajustes = _ajustes(tmp_path, asistente_califica_habilitado=True, **{**CON_BOT, falta: ""})
    assert _regla_califica(ajustes) is None
