# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_agent_bot_dos_procesos.py
"""Una persona que toma la conversación a mitad de un turno (#538) y los mensajes reenviados por
Chatwoot (#539), sobre la base real y con dos juegos de repositorios, como dos procesos."""

from __future__ import annotations

import hashlib
import hmac
import json
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from src.adapters.asistente.controllers.estados_bot import EstadosBotSobreAlmacenController
from src.application.asistente.dtos.conversacion import DecisionBotResponse
from src.domain.asistente.value_objects import PoliticaWhatsApp, Respuesta, TomaDeTurno
from src.infrastructure.fastapi.routers.asistente import agent_bot
from src.infrastructure.fastapi.routers.asistente.agent_bot import (
    procesar_evento,
    registrar_ruta_agent_bot,
)
from src.infrastructure.sqlite.repositories.chatwoot import AlmacenEstadosBotSQLite
from src.infrastructure.sqlite.repositories.turnos_bot import VENCE_SEG, TurnosBotSQLite

SECRETO = "secreto-de-prueba"
CORTE_CHATWOOT_SEG = 5  # WEBHOOK_TIMEOUT por defecto, Chatwoot 4.20.1
TEXTOS = {"pregunta": "¿Qué medida?"}
POLITICA = PoliticaWhatsApp(frozenset(), lambda _ref, _motivo: "")


class _Turno:
    id, estado, respuesta = "m1", "pedido", Respuesta("pregunta")


class _Mundo:
    """Motor, bandeja, Chatwoot y widget de mentira. `al_*` corre en ese momento."""

    def __init__(self) -> None:
        self.recibidos: list[str] = []
        self.enviados: list[str] = []
        self.etiquetas: list[str] = []
        self.leidas: frozenset[str] | None = frozenset()
        self.id_publicado: str | None = "x1"
        self.al_pensar: Callable[[], object] = lambda: None
        self.al_publicar: Callable[[], object] = lambda: None
        self.al_registrar: Callable[[], object] = lambda: None

    @property
    def estado(self) -> Any:
        return self

    def sesion_de(self, _remota: str) -> str:
        return "s1"

    def iniciar(self) -> _Turno:
        return _Turno()

    def mensaje(self, _sesion: str, texto: str) -> _Turno:
        self.recibidos.append(texto)
        self.al_pensar()
        return _Turno()

    def responder(self, _remota: str, texto: str) -> str | None:
        self.al_publicar()
        self.enviados.append(texto)
        return self.id_publicado

    def leer_etiquetas(self, _remota: str) -> frozenset[str] | None:
        return self.leidas

    def etiquetar(self, _remota: str, etiqueta: str) -> None:
        self.etiquetas.append(etiqueta)

    def registrar_mensaje_operador(self, *_a: object, **_k: object) -> None:
        self.al_registrar()

    def notificar(self, *_a: object) -> None:
        return None


class _Proceso:
    """Un proceso del servicio: repositorios propios sobre la base compartida."""

    def __init__(self, ruta: Path, mundo: _Mundo) -> None:
        self.mundo: Any = mundo
        self.estados = EstadosBotSobreAlmacenController(AlmacenEstadosBotSQLite(ruta))
        self.turnos = TurnosBotSQLite(ruta)

    def recibir(self, evento: dict[str, Any]) -> DecisionBotResponse:
        m = self.mundo
        return procesar_evento(
            evento, m, m, m, TEXTOS, m, POLITICA, self.estados, turnos=self.turnos
        )


@pytest.fixture
def mundo() -> _Mundo:
    return _Mundo()


@pytest.fixture
def procesos(tmp_path: Path, mundo: _Mundo) -> tuple[_Proceso, _Proceso]:
    return _Proceso(tmp_path / "a.sqlite", mundo), _Proceso(tmp_path / "a.sqlite", mundo)


def _visitante(id_: int | None = 1, texto: str = "hola") -> dict[str, Any]:
    evento = {
        "event": "message_created",
        "message_type": "incoming",
        "content": texto,
        "sender": {"id": 7},
        "conversation": {"id": 5},
    }
    return evento if id_ is None else {**evento, "id": id_}


PERSONA = {**_visitante(90), "message_type": "outgoing", "sender": {"type": "user"}}


def test_si_una_persona_toma_la_conversacion_en_medio_del_turno_el_bot_no_publica(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso]
) -> None:
    uno, otro = procesos
    mundo.al_pensar = lambda: otro.recibir(PERSONA)
    assert uno.recibir(_visitante(1)) == DecisionBotResponse(False, "atiende_agente")
    assert (mundo.enviados, mundo.etiquetas) == ([], ["atiende_agente"])
    mundo.al_pensar = lambda: None
    for proceso in procesos:
        assert proceso.recibir(_visitante(2)).motivo in ("atiende_agente", "repetido")
    assert mundo.recibidos == ["hola"]


def test_si_la_toma_mientras_se_publica_el_silencio_no_se_borra(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso]
) -> None:
    uno, otro = procesos
    mundo.al_publicar = lambda: otro.recibir(PERSONA)
    assert uno.recibir(_visitante(1)).respondio is True  # ya estaba saliendo
    assert uno.recibir(_visitante(2)) == DecisionBotResponse(False, "atiende_agente")
    assert len(mundo.enviados) == 1


def test_un_reenvio_se_contesta_una_sola_vez(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso]
) -> None:
    uno, otro = procesos
    assert uno.recibir(_visitante(1)).respondio is True
    assert otro.recibir(_visitante(1)) == DecisionBotResponse(False, "repetido")
    assert otro.recibir(_visitante(2)).respondio is True  # mismo texto, otro mensaje
    assert (len(mundo.enviados), len(mundo.recibidos)) == (2, 2)


def test_un_reenvio_que_llega_durante_el_turno_queda_ocupado(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso]
) -> None:
    uno, otro = procesos
    vistos: list[DecisionBotResponse] = []
    mundo.al_publicar = lambda: vistos.append(otro.recibir(_visitante(1)))
    assert uno.recibir(_visitante(1)).respondio is True
    assert vistos == [DecisionBotResponse(False, "ocupado", reintentar=True)]
    assert len(mundo.enviados) == 1


def _falla() -> None:
    raise RuntimeError("corte de prueba")


def test_si_falla_antes_de_publicar_el_reenvio_se_atiende(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso]
) -> None:
    mundo.al_pensar = _falla
    with pytest.raises(RuntimeError):
        procesos[0].recibir(_visitante(1))
    mundo.al_pensar = lambda: None
    assert procesos[1].recibir(_visitante(1)).respondio is True
    assert len(mundo.enviados) == 1


def test_si_falla_despues_de_publicar_el_reenvio_no_repite_la_respuesta(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso]
) -> None:
    mundo.al_registrar = _falla
    with pytest.raises(RuntimeError):
        procesos[0].recibir(_visitante(1))
    assert procesos[1].recibir(_visitante(1)) == DecisionBotResponse(False, "repetido")
    assert len(mundo.enviados) == 1


@pytest.mark.parametrize("publica", [True, False])
def test_el_estado_se_guarda_solo_si_la_respuesta_salio(
    mundo: _Mundo,
    procesos: tuple[_Proceso, _Proceso],
    monkeypatch: pytest.MonkeyPatch,
    publica: bool,
) -> None:
    uno, otro = procesos
    monkeypatch.setattr(_Turno, "estado", "cierre")
    setattr(mundo, "al_registrar" if publica else "al_publicar", _falla)
    with pytest.raises(RuntimeError):
        uno.recibir(_visitante(1))
    guardado = otro.estados.obtener("5")
    assert guardado is not None and guardado.cerrada is publica


def test_si_publica_y_no_puede_anotarlo_el_reenvio_no_repite_la_respuesta(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(procesos[0].turnos, "terminar", lambda *_a: _falla())
    assert procesos[0].recibir(_visitante(1)).respondio is True
    assert procesos[1].recibir(_visitante(1)).motivo == "ocupado"
    assert len(mundo.enviados) == 1


def test_sin_poder_leer_las_etiquetas_pide_el_reenvio_y_despues_lo_atiende(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso]
) -> None:
    mundo.leidas = None
    assert _ruta(procesos[0])(_visitante(1)).status_code == 429
    mundo.leidas = frozenset()
    assert procesos[1].recibir(_visitante(1)).respondio is True


def test_si_chatwoot_no_confirma_la_publicacion_no_se_reintenta(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso]
) -> None:
    mundo.id_publicado = None
    assert procesos[0].recibir(_visitante(1)) == DecisionBotResponse(False, "error_chatwoot")
    assert procesos[1].recibir(_visitante(1)).motivo == "repetido"


def test_un_evento_sin_id_se_atiende_siempre(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso]
) -> None:
    assert [procesos[0].recibir(_visitante(None)).respondio for _ in range(2)] == [True, True]


def test_dos_mensajes_seguidos_en_dos_procesos_se_atienden_en_orden(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso]
) -> None:
    uno, otro = procesos
    pensando, seguir = threading.Event(), threading.Event()

    def pensar() -> None:
        if len(mundo.recibidos) == 1:
            pensando.set()
            assert seguir.wait(10)

    mundo.al_pensar = pensar
    primero = threading.Thread(target=uno.recibir, args=(_visitante(1, "primero"),))
    segundo = threading.Thread(target=otro.recibir, args=(_visitante(2, "segundo"),))
    primero.start()
    try:
        assert pensando.wait(10)
        segundo.start()
        segundo.join(0.5)
        assert segundo.is_alive() and mundo.recibidos == ["primero"]
    finally:
        seguir.set()
        primero.join(10)
        segundo.join(10)
    assert mundo.recibidos == ["primero", "segundo"] and len(mundo.enviados) == 2


def test_si_la_conversacion_sigue_tomada_pide_el_reenvio(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso], monkeypatch: pytest.MonkeyPatch
) -> None:
    uno, otro = procesos
    assert otro.turnos.tomar_conversacion("5", "otro")
    enviar = _ruta(uno)
    monkeypatch.setattr(agent_bot, "ESPERA_TURNO_SEG", 0.2)
    assert enviar(_visitante(1)).status_code == 429
    otro.turnos.soltar_conversacion("5", "otro")
    assert uno.recibir(_visitante(1)).respondio is True
    assert len(mundo.enviados) == 1


def test_el_turno_de_un_proceso_cortado_vence_y_solo_lo_suelta_su_dueno(tmp_path: Path) -> None:
    hora = [datetime(2026, 12, 29, tzinfo=UTC)]
    turnos = TurnosBotSQLite(tmp_path / "b.sqlite", ahora=lambda: hora[0])
    assert turnos.tomar_conversacion("5", "cortado")
    turnos.soltar_conversacion("5", "otro")
    hora[0] += timedelta(seconds=VENCE_SEG)
    assert not turnos.tomar_conversacion("5", "otro")
    hora[0] += timedelta(seconds=1)
    assert turnos.tomar_conversacion("5", "otro")


def _ruta(proceso: _Proceso) -> Callable[[dict[str, Any]], Any]:
    router, app, m = APIRouter(), FastAPI(), proceso.mundo
    registrar_ruta_agent_bot(
        router,
        SECRETO,
        m,
        m,
        m,
        TEXTOS,
        m,
        POLITICA,
        estados=proceso.estados,
        turnos=proceso.turnos,
    )
    app.include_router(router)
    cliente = TestClient(app)
    cliente.__enter__()  # un solo bucle de eventos para todos los pedidos

    def enviar(evento: dict[str, Any]) -> Any:
        cuerpo, ts = json.dumps(evento).encode(), str(int(time.time()))
        firma = hmac.new(SECRETO.encode(), f"{ts}.".encode() + cuerpo, hashlib.sha256).hexdigest()
        cabeceras = {"X-Chatwoot-Timestamp": ts, "X-Chatwoot-Signature": f"sha256={firma}"}
        return cliente.post("/agent-bot", content=cuerpo, headers=cabeceras)

    return enviar


def test_la_ruta_pide_el_reenvio_solo_si_el_mensaje_esta_en_curso(
    procesos: tuple[_Proceso, _Proceso],
) -> None:
    uno, otro = procesos
    enviar = _ruta(uno)
    assert otro.turnos.tomar("5", "1", "otro") is TomaDeTurno.TOMADO
    assert enviar(_visitante(1)).status_code == 429
    otro.turnos.terminar("1", "otro")
    respuesta = enviar(_visitante(1))
    assert (respuesta.status_code, respuesta.json()) == (200, {"ok": True, "respondio": False})


def test_el_aviso_de_una_persona_no_hace_fila_detras_del_turno_del_bot(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso]
) -> None:
    enviar = _ruta(procesos[0])
    pensando, seguir = threading.Event(), threading.Event()

    def pensar() -> None:
        pensando.set()
        assert seguir.wait(10)

    mundo.al_pensar = pensar
    turno = threading.Thread(target=enviar, args=(_visitante(1),))
    turno.start()
    try:
        assert pensando.wait(10)
        persona = threading.Thread(target=enviar, args=(PERSONA,))
        persona.start()
        persona.join(5)
        assert not persona.is_alive()
        assert mundo.etiquetas == ["atiende_agente"]
    finally:
        seguir.set()
        turno.join(10)
    assert mundo.enviados == []


def test_la_espera_es_una_sola_entre_la_fila_del_proceso_y_el_otro_proceso(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso]
) -> None:
    """El otro proceso no suelta la conversación. Dos mensajes llegan juntos al mismo proceso: uno
    espera en la base y el otro en la fila. Los dos reciben el 429 antes del corte de Chatwoot."""
    uno, otro = procesos
    assert otro.turnos.tomar_conversacion("5", "otro")
    enviar = _ruta(uno)

    def medir(id_: int) -> tuple[int, float]:
        inicio = time.monotonic()
        return enviar(_visitante(id_)).status_code, time.monotonic() - inicio

    with ThreadPoolExecutor(2) as hilos:
        resultados = list(hilos.map(medir, (1, 2)))
    assert [estado for estado, _ in resultados] == [429, 429]
    assert max(demora for _, demora in resultados) < CORTE_CHATWOOT_SEG - 1
    otro.turnos.soltar_conversacion("5", "otro")
    assert [enviar(_visitante(i)).json()["respondio"] for i in (1, 2)] == [True, True]


def test_un_turno_largo_en_el_mismo_proceso_no_deja_al_siguiente_sin_reenvio(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(agent_bot, "ESPERA_TURNO_SEG", 0.2)
    pensando, seguir = threading.Event(), threading.Event()

    def pensar() -> None:
        pensando.set()
        assert seguir.wait(10)

    mundo.al_pensar = pensar
    enviar = _ruta(procesos[0])
    with ThreadPoolExecutor(1) as hilos:
        primero = hilos.submit(enviar, _visitante(1, "primero"))
        try:
            assert pensando.wait(10)
            assert enviar(_visitante(2, "segundo")).status_code == 429
            assert enviar(PERSONA).status_code == 200, "una persona calla al bot sin esperar"
        finally:
            seguir.set()
        assert primero.result(10).status_code == 200
    assert mundo.recibidos == ["primero"]
