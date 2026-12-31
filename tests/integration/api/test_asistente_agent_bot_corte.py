# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_agent_bot_corte.py
"""El proceso se corta alrededor de la publicación: lo hecho no se pierde y el reenvío de Chatwoot
no publica dos veces. Sobre la base real y con un proceso nuevo que atiende el reenvío."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from src.adapters.asistente.controllers.estados_bot import EstadosBotSobreAlmacenController
from src.domain.asistente.entities import EstadoBot
from src.domain.asistente.exceptions import PublicacionRechazada
from src.domain.asistente.value_objects import PoliticaWhatsApp, Respuesta
from src.infrastructure.fastapi.routers.asistente.agent_bot import procesar_evento
from src.infrastructure.sqlite.repositories.chatwoot import AlmacenEstadosBotSQLite
from src.infrastructure.sqlite.repositories.turnos_bot import VENCE_SEG, TurnosBotSQLite

MOTIVO = "pedido_cliente"
POLITICA = PoliticaWhatsApp(frozenset({MOTIVO}), lambda ref, motivo: f"wa:{ref}:{motivo}")
EVENTO: dict[str, Any] = {
    "event": "message_created",
    "message_type": "incoming",
    "content": "quiero hablar con una persona",
    "sender": {"id": 7},
    "conversation": {"id": 5},
    "id": 1,
}


class Corte(BaseException):
    """El proceso muere: no lo atrapa ningún `except Exception`."""


def _cortar() -> None:
    raise Corte


class _Turno:
    sigue = False
    pasos: tuple[str, ...] = ()
    id, estado, respuesta = "m1", "derivada", Respuesta("derivar_pedido_del_cliente")


class _Mundo:
    """Motor, bandeja, Chatwoot y widget de mentira. `al_*` corre en ese momento."""

    def __init__(self) -> None:
        self.publicados: list[str] = []
        self.deshechos = 0
        self.id_publicado: str | None = "x1"
        self.al_publicar: Callable[[], object] = lambda: None
        self.al_etiquetar: Callable[[], object] = lambda: None
        self.al_registrar: Callable[[], object] = lambda: None

    @property
    def estado(self) -> Any:
        return self

    def sesion_de(self, _remota: str) -> str:
        return "s1"

    def iniciar(self) -> _Turno:
        return _Turno()

    def mensaje(self, _sesion: str, _texto: str) -> _Turno:
        return _Turno()

    def deshacer(self, _turno: object) -> None:
        self.deshechos += 1

    def responder(self, _remota: str, texto: str) -> str | None:
        self.publicados.append(texto)  # Chatwoot pudo recibirlo
        self.al_publicar()
        return self.id_publicado

    def tiene_persona(self, _remota: str, _limite: float) -> bool:
        return False

    def leer_etiquetas(self, _remota: str) -> frozenset[str]:
        return frozenset()

    def etiquetar(self, _remota: str, _etiqueta: str) -> None:
        self.al_etiquetar()

    def registrar_mensaje_operador(self, *_a: object, **_k: object) -> None:
        self.al_registrar()

    def notificar(self, *_a: object) -> None:
        return None


def _recibir(ruta: Path, mundo: Any, despues: float = 0) -> str:
    """Un proceso nuevo recibe el evento, `despues` segundos más tarde."""
    turnos = TurnosBotSQLite(ruta, ahora=lambda: datetime.now(UTC) + timedelta(seconds=despues))
    estados = EstadosBotSobreAlmacenController(AlmacenEstadosBotSQLite(ruta))
    return procesar_evento(
        EVENTO, mundo, mundo, mundo, {}, mundo, POLITICA, estados, turnos=turnos
    ).motivo


def _estado(ruta: Path) -> EstadoBot | None:
    return EstadosBotSobreAlmacenController(AlmacenEstadosBotSQLite(ruta)).obtener("5")


@pytest.mark.parametrize("momento", ["al_publicar", "al_etiquetar", "al_registrar"])
def test_un_corte_despues_de_publicar_conserva_lo_hecho_y_el_reenvio_no_repite(
    tmp_path: Path, momento: str
) -> None:
    ruta, mundo = tmp_path / "a.sqlite", _Mundo()
    setattr(mundo, momento, _cortar)
    with pytest.raises(Corte):
        _recibir(ruta, mundo)
    estado = _estado(ruta)
    assert estado is not None
    assert (estado.wa_enviado, estado.motivo_wa, estado.cerrada) == (True, MOTIVO, True)
    assert _recibir(ruta, mundo, despues=VENCE_SEG + 1) == "repetido"
    assert len(mundo.publicados) == 1


def test_si_no_se_puede_guardar_el_estado_no_se_publica_y_el_reenvio_lo_atiende(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ruta, mundo = tmp_path / "a.sqlite", _Mundo()
    guardar = EstadosBotSobreAlmacenController.guardar

    def falla_al_derivar(self: Any, remota_id: str, estado: EstadoBot) -> None:
        if estado.wa_enviado:
            raise OSError("base ocupada")
        guardar(self, remota_id, estado)

    monkeypatch.setattr(EstadosBotSobreAlmacenController, "guardar", falla_al_derivar)
    with pytest.raises(OSError, match="ocupada"):
        _recibir(ruta, mundo)
    assert mundo.publicados == []
    monkeypatch.setattr(EstadosBotSobreAlmacenController, "guardar", guardar)
    assert _recibir(ruta, mundo) == "derivado"
    assert len(mundo.publicados) == 1


class _Muere:
    """Turnos que mueren justo al anotar: todavía no salió nada."""

    def __init__(self, turnos: TurnosBotSQLite) -> None:
        self._turnos = turnos

    def terminar(self, _mensaje_id: str, _dueno: str) -> None:
        raise Corte

    def __getattr__(self, nombre: str) -> Any:
        return getattr(self._turnos, nombre)


def test_un_corte_antes_de_publicar_no_publica_y_el_reenvio_tardio_atiende(tmp_path: Path) -> None:
    ruta, mundo = tmp_path / "a.sqlite", _Mundo()
    estados = EstadosBotSobreAlmacenController(AlmacenEstadosBotSQLite(ruta))
    turnos: Any = _Muere(TurnosBotSQLite(ruta))
    otro: Any = mundo
    with pytest.raises(Corte):
        procesar_evento(EVENTO, otro, otro, otro, {}, otro, POLITICA, estados, turnos=turnos)
    assert mundo.publicados == []
    assert _recibir(ruta, mundo, despues=VENCE_SEG + 1) == "derivado"
    assert len(mundo.publicados) == 1


def _rechazar() -> None:
    raise PublicacionRechazada


def test_si_chatwoot_rechaza_se_deshace_y_el_reenvio_contesta(tmp_path: Path) -> None:
    ruta, mundo = tmp_path / "a.sqlite", _Mundo()
    mundo.al_publicar = _rechazar
    assert _recibir(ruta, mundo) == "rechazada"
    estado = _estado(ruta)
    assert estado is not None
    assert (estado.wa_enviado, estado.cerrada) == (False, False)
    assert mundo.deshechos == 1
    mundo.al_publicar = lambda: None
    assert _recibir(ruta, mundo) == "derivado"


def test_si_se_vence_la_espera_no_se_publica_de_nuevo_y_el_enlace_queda_disponible(
    tmp_path: Path,
) -> None:
    ruta, mundo = tmp_path / "a.sqlite", _Mundo()
    mundo.id_publicado = None
    assert _recibir(ruta, mundo) == "error_chatwoot"
    assert _recibir(ruta, mundo, despues=VENCE_SEG + 1) == "repetido"
    assert len(mundo.publicados) == 1 and mundo.deshechos == 1
    estado = _estado(ruta)
    assert estado is not None
    assert (estado.wa_enviado, estado.cerrada) == (False, False)


def test_otro_proceso_que_recibe_lo_mismo_mientras_se_publica_no_publica(tmp_path: Path) -> None:
    ruta, mundo = tmp_path / "a.sqlite", _Mundo()
    otro: list[str] = []
    mundo.al_publicar = lambda: otro.append(_recibir(ruta, mundo))
    assert _recibir(ruta, mundo) == "derivado"
    assert otro == ["repetido"] and len(mundo.publicados) == 1
