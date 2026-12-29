# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_estado_chatwoot_compartido.py
"""Estado de Chatwoot compartido entre procesos (T9a).

Dos instancias sobre la misma base SQLite se comportan como dos workers de uvicorn: lo que escribe
una, lo lee la otra. Es la prueba del problema de staging: el inicio cae en un worker y el mensaje
en otro.
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import pytest
from src.adapters.asistente.controllers.estados_bot import (
    EstadosBotMemoriaController,
    EstadosBotSobreAlmacenController,
)
from src.adapters.asistente.controllers.metricas import ContadoresController
from src.adapters.asistente.gateways.chatwoot_http import ChatwootHttpGateway
from src.domain.asistente.entities import EstadoBot
from src.domain.asistente.ports import EstadosBotRepository
from src.domain.asistente.value_objects import MensajeOperador
from src.infrastructure.sqlite.repositories.chatwoot import (
    AlmacenEstadosBotSQLite,
    ContadoresSQLite,
    EstadoChatwootSQLite,
)


def _transporte_que_crea(remota_id: int, source_id: str):  # type: ignore[no-untyped-def]
    """Simula la Public API: el contacto y la conversación que Chatwoot devuelve."""

    def transporte(req: urllib.request.Request, timeout: float) -> tuple[int, bytes]:
        if req.full_url.endswith("/contacts"):
            cuerpo: dict[str, object] = {"source_id": source_id}
        else:
            cuerpo = {"id": remota_id}
        return 200, json.dumps(cuerpo).encode("utf-8")

    return transporte


def test_vinculo_y_pendientes_de_un_worker_se_ven_en_el_otro(tmp_path: Path) -> None:
    ruta = tmp_path / "asistente.sqlite"
    worker_inicio = EstadoChatwootSQLite(ruta)
    worker_mensaje = EstadoChatwootSQLite(ruta)

    worker_inicio.vincular("sesion-1", "562", "contacto-9")

    assert worker_mensaje.remota_de("sesion-1") == "562"
    assert worker_mensaje.sesion_de("562") == "sesion-1"
    assert worker_mensaje.source_de("sesion-1") == "contacto-9"
    assert worker_mensaje.sesion_de("otra") is None


def test_un_mensaje_del_operador_se_entrega_una_sola_vez_entre_procesos(tmp_path: Path) -> None:
    ruta = tmp_path / "asistente.sqlite"
    uno, otro = EstadoChatwootSQLite(ruta), EstadoChatwootSQLite(ruta)
    mensaje = MensajeOperador(id="m-1", conversacion_id="sesion-1", contenido="Hola, soy Ana")

    assert uno.encolar("sesion-1", mensaje) is True
    assert otro.encolar("sesion-1", mensaje) is False  # el webhook llega dos veces: dedupe

    nuevos, total = otro.entrantes("sesion-1", 0)
    assert [m.contenido for m in nuevos] == ["Hola, soy Ana"]
    assert total == 1
    assert uno.entrantes("sesion-1", 1) == ([], 1)  # el cursor del widget avanza


def test_el_adaptador_inicia_en_un_proceso_y_el_operador_responde_en_otro(tmp_path: Path) -> None:
    ruta = tmp_path / "asistente.sqlite"
    worker_a = ChatwootHttpGateway(
        "https://cw.ejemplo.test",
        "inbox-1",
        transporte=_transporte_que_crea(562, "contacto-9"),
        estado=EstadoChatwootSQLite(ruta),
    )
    worker_b = ChatwootHttpGateway(
        "https://cw.ejemplo.test",
        "inbox-1",
        estado=EstadoChatwootSQLite(ruta),
    )

    remota = worker_a.iniciar_conversacion("sesion-1")
    assert remota == "562"
    # El webhook de la bandeja llega al otro worker y registra la respuesta del operador:
    assert worker_b.registrar_mensaje_operador("562", "Te respondo ya", mensaje_id="m-9") == (
        "sesion-1"
    )
    # El widget, por polling en el primero, la ve:
    nuevos, _ = worker_a.mensajes_operador("sesion-1", desde=0)
    assert [m.contenido for m in nuevos] == ["Te respondo ya"]


def test_el_estado_del_bot_se_comparte_entre_procesos(tmp_path: Path) -> None:
    ruta = tmp_path / "asistente.sqlite"
    estados_a = EstadosBotSobreAlmacenController(AlmacenEstadosBotSQLite(ruta))
    estados_b = EstadosBotSobreAlmacenController(AlmacenEstadosBotSQLite(ruta))

    assert estados_b.obtener("562") is None
    estados_a.guardar("562", EstadoBot(motor="motor-1", silenciada=True))

    leido = estados_b.obtener("562")
    assert leido == EstadoBot(motor="motor-1", silenciada=True)


def test_los_contadores_suman_todos_los_procesos(tmp_path: Path) -> None:
    ruta = tmp_path / "asistente.sqlite"
    worker_a = ContadoresController(ContadoresSQLite(ruta))
    worker_b = ContadoresController(ContadoresSQLite(ruta))

    worker_a.registrar(True, "respondio")
    worker_b.registrar(False, "atiende_agente")
    worker_b.registrar(False, "error_chatwoot")

    cifras = worker_a.snapshot()
    assert cifras["eventos"] == 3
    assert cifras["respondidos"] == 1
    assert cifras["errores_chatwoot"] == 1
    assert cifras["ignorados_por_motivo"] == {"atiende_agente": 1, "error_chatwoot": 1}


@pytest.fixture(params=["memoria", "sqlite"])
def estados(request: pytest.FixtureRequest, tmp_path: Path) -> EstadosBotRepository:
    if request.param == "memoria":
        return EstadosBotMemoriaController()
    return EstadosBotSobreAlmacenController(AlmacenEstadosBotSQLite(tmp_path / "a.sqlite"))


def test_guardar_un_estado_leido_antes_no_borra_el_silencio(estados: EstadosBotRepository) -> None:
    estados.guardar("1", EstadoBot(motor="m1"))
    viejo = estados.obtener("1")
    assert viejo is not None
    assert estados.silenciar("1") is True
    viejo.motor, viejo.wa_enviado = "m2", True
    estados.guardar("1", viejo)
    assert estados.obtener("1") == EstadoBot(motor="m2", wa_enviado=True, silenciada=True)


def test_silenciar_avisa_solo_la_primera_vez(estados: EstadosBotRepository) -> None:
    assert [estados.silenciar("1"), estados.silenciar("1")] == [True, False]
    assert estados.obtener("1") == EstadoBot(motor="", silenciada=True)
    estados.guardar("2", EstadoBot(motor="m", silenciada=True))
    assert estados.silenciar("2") is False
