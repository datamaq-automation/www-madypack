# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_agent_bot_reintento.py
"""Después de un mensaje sin respuesta, la persona escribe de nuevo y el bot sigue desde el paso
correcto. Con el motor real y el recorrido que califica."""

from __future__ import annotations

from decimal import Decimal
from itertools import count
from typing import Any

import pytest
from src.adapters.asistente.controllers.estados_bot import (
    EstadosBotMemoriaController,
    TurnosBotMemoriaController,
)
from src.adapters.asistente.gateways.faq_yaml import cargar_textos
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.exceptions import PublicacionRechazada
from src.domain.asistente.services.califica import ReglaCalifica
from src.domain.asistente.value_objects import PoliticaWhatsApp
from src.infrastructure.fastapi.routers.asistente.agent_bot import procesar_evento

from tests.unit.application.fakes import RelojFijo
from tests.unit.asistente.test_conversar import CotizadorFijo, RepoEnMemoria
from tests.unit.catalogo.vigente import CATALOGO

POLITICA = PoliticaWhatsApp(frozenset({"calificado"}), lambda _r, _m, resumen="": "wa:enlace")


class _Chat:
    """Chatwoot de mentira sobre el motor y los textos reales. `falla` afecta una publicación."""

    def __init__(self) -> None:
        self.repo, self.llegados = RepoEnMemoria(), list[str]()
        self.conversar = Conversar(
            self.repo,
            CotizadorFijo(Decimal("1")),
            RelojFijo(),
            catalogo=CATALOGO,
            regla=ReglaCalifica(1000),
        )
        self.estados, self.turnos = EstadosBotMemoriaController(), TurnosBotMemoriaController()
        self.falla: str | None = None
        self.ids = count(1)

    @property
    def estado(self) -> Any:
        return self

    def sesion_de(self, _remota: str) -> None:
        return None

    def responder(self, _remota: str, texto: str) -> str | None:
        falla, self.falla = self.falla, None
        if falla == "rechazo":
            raise PublicacionRechazada
        if falla == "duda":  # venció la espera y no llegó
            return None
        self.llegados.append(texto)
        return "x1"

    def tiene_persona(self, *_a: object) -> bool:
        return False

    def leer_etiquetas(self, _remota: str) -> frozenset[str]:
        return frozenset()

    def etiquetar(self, *_a: object) -> None:
        return None

    def registrar_mensaje_operador(self, *_a: object, **_k: object) -> None:
        return None

    def notificar(self, *_a: object) -> None:
        return None

    def escribir(self, texto: str, id_: int | None = None) -> str:
        evento = {
            "event": "message_created",
            "message_type": "incoming",
            "content": texto,
            "sender": {"id": 7},
            "conversation": {"id": 5},
            "id": id_ or next(self.ids),
        }
        doble: Any = self
        return procesar_evento(
            evento,
            self.conversar,
            doble,
            doble,
            cargar_textos(),
            doble,
            POLITICA,
            self.estados,
            turnos=self.turnos,
        ).motivo


def _por_confirmar() -> _Chat:
    chat = _Chat()
    chat.escribir("2000 bolsas blancas 22x30 con manija sin logo")
    assert "Confirmás" in chat.llegados[-1]
    return chat


def test_tras_un_rechazo_el_reenvio_del_mismo_mensaje_trae_el_enlace() -> None:
    chat = _por_confirmar()
    chat.falla = "rechazo"
    assert chat.escribir("sí", id_=50) == "rechazada"
    assert chat.escribir("sí", id_=50) == "derivado"
    assert chat.llegados[-1].endswith("wa:enlace")


def test_si_no_se_supo_que_paso_con_el_enlace_el_siguiente_mensaje_lo_trae() -> None:
    chat = _por_confirmar()
    chat.falla = "duda"
    assert chat.escribir("sí", id_=50) == "error_chatwoot"
    assert chat.escribir("sí", id_=50) == "repetido"
    assert chat.escribir("sí") == "derivado"
    assert chat.llegados[-1].endswith("wa:enlace")


@pytest.mark.parametrize("falla", ["rechazo", "duda"])
def test_a_mitad_del_pedido_el_bot_sigue_sin_perder_lo_dicho(falla: str) -> None:
    chat = _Chat()
    chat.escribir("2000 bolsas")
    chat.falla = falla
    chat.escribir("22x30", id_=50)
    if falla == "rechazo":
        chat.escribir("22x30", id_=50)
    else:
        chat.escribir("hola?")
    assert "papel" in chat.llegados[-1], chat.llegados[-1]
    chat.escribir("Kraft blanco")
    assert "manija" in chat.llegados[-1]


def _fallar_una_vez(monkeypatch: pytest.MonkeyPatch, objeto: object, nombre: str) -> None:
    original = getattr(objeto, nombre)

    def falla(*_a: object, **_k: object) -> None:
        monkeypatch.setattr(objeto, nombre, original)
        raise OSError("falla pasajera")

    monkeypatch.setattr(objeto, nombre, falla)


@pytest.mark.parametrize("donde", ["al_guardar", "al_armar_la_respuesta"])
def test_si_algo_falla_antes_de_publicar_el_reenvio_trae_el_enlace(
    donde: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    chat = _por_confirmar()
    if donde == "al_guardar":
        _fallar_una_vez(monkeypatch, chat.estados, "guardar")
    else:  # la lectura de quién calló al bot, ya con la respuesta armada
        lecturas = chat.estados.obtener
        veces = count(1)

        def obtener(remota_id: str) -> Any:
            if next(veces) == 2:
                raise OSError("falla pasajera")
            return lecturas(remota_id)

        monkeypatch.setattr(chat.estados, "obtener", obtener)
    with pytest.raises(OSError, match="pasajera"):
        chat.escribir("sí", id_=50)
    assert chat.escribir("sí", id_=50) == "derivado"
    assert chat.llegados[-1].endswith("wa:enlace")
