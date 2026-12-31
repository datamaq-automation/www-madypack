# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_sin_bloquear.py
"""Una llamada lenta del asistente no frena al resto del proceso (#530).

Sin tiempos fijos: el trabajo lento espera hasta que la prueba lo libera, y la prueba lo libera
después de que otra ruta respondió. Si el proceso se bloquea, se agota LIMITE_S.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.adapters.asistente.gateways.chatwoot_memoria import BuzonChatwootMemoriaGateway
from src.adapters.asistente.gateways.faq_yaml import cargar_textos
from src.adapters.asistente.gateways.flexografia_yaml import cargar_flexografia
from src.application.asistente.use_cases.conversar import Conversar, Turno
from src.infrastructure.fastapi.dependencies.trabajos import SinTurnoError, TrabajosEnHilos
from src.infrastructure.fastapi.routers.asistente import chatwoot_rutas
from src.infrastructure.fastapi.routers.asistente.api import crear_router_asistente
from src.infrastructure.fastapi.routers.asistente.chatwoot_rutas import NotificadorWs

from tests.integration.api.test_asistente_agent_bot import (
    SECRETO,
    _Cotizador,
    _evento,
    _firmar,
    _Reloj,
    _Repo,
    _Responder,
)
from tests.unit.catalogo.vigente import CATALOGO

LIMITE_S = 3  # solo se agota si la prueba va a fallar


class _Traba:
    """La primera llamada queda esperando hasta que la prueba la libera."""

    def __init__(self) -> None:
        self.entro = threading.Event()
        self.liberar = threading.Event()
        self.agotada = False

    def esperar(self) -> None:
        if not self.entro.is_set():
            self.entro.set()
            self.agotada = not self.liberar.wait(LIMITE_S)


class _ResponderLento(_Responder):
    def __init__(self, traba: _Traba) -> None:
        super().__init__()
        self._traba = traba

    def responder(self, conversacion_remota_id: str, contenido: str) -> str | None:
        self._traba.esperar()
        return super().responder(conversacion_remota_id, contenido)


class _BuzonLento(BuzonChatwootMemoriaGateway):
    def __init__(self, traba: _Traba) -> None:
        super().__init__()
        self._traba = traba

    def enviar_audio(self, sesion_id: str, audio_wav: bytes, nombre: str = "consulta.wav") -> bool:
        self._traba.esperar()
        return super().enviar_audio(sesion_id, audio_wav, nombre)


class _LogoLento:
    def __init__(self, traba: _Traba) -> None:
        self._traba = traba

    def execute(self, _pedido: object) -> object:
        self._traba.esperar()
        raise ValueError("imagen de prueba")


class _ConversarEspia(Conversar):
    def __init__(self) -> None:
        super().__init__(_Repo(), _Cotizador(), _Reloj(), faq=None, catalogo=CATALOGO)
        self.vistos: list[str] = []

    def mensaje(self, id_: str, texto: str) -> Turno | None:
        self.vistos.append(texto)
        return super().mensaje(id_, texto)


def _app(buzon: BuzonChatwootMemoriaGateway, conversar: Conversar, **opciones: Any) -> FastAPI:
    app = FastAPI()

    @app.get("/otra")
    async def otra() -> dict[str, bool]:
        return {"ok": True}

    app.include_router(
        crear_router_asistente(
            conversar,
            lambda _r, _t: None,
            cargar_textos(),
            chatwoot=buzon,
            secreto_agent_bot=SECRETO,
            **opciones,
        )
    )
    return app


def _pedido_bot(remota: str, texto: str = "hola") -> dict[str, Any]:
    cuerpo = json.dumps(_evento(remota, content=texto)).encode()
    ts = str(int(time.time()))
    cabeceras = {"x-chatwoot-timestamp": ts, "x-chatwoot-signature": _firmar(cuerpo, ts)}
    return {"url": "/api/asistente/agent-bot", "content": cuerpo, "headers": cabeceras}


def _remota(buzon: BuzonChatwootMemoriaGateway, conversar: Conversar) -> tuple[str, str]:
    sesion = conversar.iniciar().id
    buzon.iniciar_conversacion(sesion)
    return sesion, str(buzon.estado.remota_de(sesion))


def _con_cliente(app: FastAPI, prueba: Callable[[httpx.AsyncClient], Awaitable[None]]) -> None:
    async def correr() -> None:
        transporte = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transporte, base_url="http://test") as cliente:
            await prueba(cliente)

    asyncio.run(correr())


def _otra_ruta_responde(app: FastAPI, traba: _Traba, pedido: dict[str, Any], codigo: int) -> None:
    async def prueba(cliente: httpx.AsyncClient) -> None:
        lenta = asyncio.create_task(cliente.post(**pedido))
        assert await asyncio.to_thread(traba.entro.wait, LIMITE_S)
        assert (await cliente.get("/otra")).status_code == 200
        traba.liberar.set()
        assert (await lenta).status_code == codigo

    _con_cliente(app, prueba)
    assert not traba.agotada, "la otra ruta tuvo que esperar a la lenta"


def test_chatwoot_lento_no_frena_otra_ruta() -> None:
    traba, buzon, conversar = _Traba(), BuzonChatwootMemoriaGateway(), _ConversarEspia()
    _, remota = _remota(buzon, conversar)
    app = _app(buzon, conversar, agente_bot=_ResponderLento(traba))
    _otra_ruta_responde(app, traba, _pedido_bot(remota), 200)


def test_audio_lento_no_frena_otra_ruta() -> None:
    traba, conversar = _Traba(), _ConversarEspia()
    buzon = _BuzonLento(traba)
    sesion, _ = _remota(buzon, conversar)
    app = _app(buzon, conversar, audio_habilitado=True)
    pedido = {"url": f"/api/asistente/conversaciones/{sesion}/audio", "content": b"audio"}
    _otra_ruta_responde(app, traba, pedido, 200)


def test_logo_lento_no_frena_otra_ruta() -> None:
    traba = _Traba()
    app = _app(
        BuzonChatwootMemoriaGateway(),
        _ConversarEspia(),
        caso_logo=_LogoLento(traba),
        config_flexo=cargar_flexografia(),
    )
    pedido = {"url": "/api/asistente/vista-previa-logo", "files": {"archivo": ("l.png", b"x")}}
    _otra_ruta_responde(app, traba, pedido, 422)


def test_una_conversacion_va_en_orden_y_no_frena_a_las_otras() -> None:
    traba, buzon, conversar = _Traba(), BuzonChatwootMemoriaGateway(), _ConversarEspia()
    responder = _ResponderLento(traba)
    (_, a), (_, b) = _remota(buzon, conversar), _remota(buzon, conversar)
    app = _app(buzon, conversar, agente_bot=responder)

    async def prueba(cliente: httpx.AsyncClient) -> None:
        primero = asyncio.create_task(cliente.post(**_pedido_bot(a, "2000 bolsas")))
        assert await asyncio.to_thread(traba.entro.wait, LIMITE_S)
        segundo = asyncio.create_task(cliente.post(**_pedido_bot(a, "kraft marrón")))
        otra = await cliente.post(**_pedido_bot(b, "hola"))
        assert otra.json()["respondio"] is True
        await asyncio.sleep(0.2)  # si no hubiera turno, el segundo ya habría entrado
        assert conversar.vistos == ["2000 bolsas", "hola"], "el segundo espera su turno"
        traba.liberar.set()
        for respuesta in await asyncio.gather(primero, segundo):
            assert respuesta.json()["respondio"] is True

    _con_cliente(app, prueba)
    assert not traba.agotada
    assert conversar.vistos == ["2000 bolsas", "hola", "kraft marrón"]
    assert [remota for remota, _ in responder.enviados] == [b, a, a], "una respuesta por mensaje"


def test_el_aviso_del_bot_despierta_al_websocket(monkeypatch: pytest.MonkeyPatch) -> None:
    # Con la revisión periódica casi apagada, solo el aviso puede traer el mensaje a tiempo.
    monkeypatch.setattr(chatwoot_rutas, "INTERVALO_ENTREGA_WS_SEG", 2 * LIMITE_S)
    buzon, conversar = BuzonChatwootMemoriaGateway(), _ConversarEspia()
    sesion, remota = _remota(buzon, conversar)
    with (
        TestClient(_app(buzon, conversar, agente_bot=_Responder())) as cliente,
        cliente.websocket_connect(f"/api/asistente/conversaciones/{sesion}/ws") as ws,
    ):
        inicio = time.monotonic()
        assert cliente.post(**_pedido_bot(remota)).json()["respondio"] is True
        assert ws.receive_json()["id"] == "msg-1"
        assert time.monotonic() - inicio < LIMITE_S


def test_el_aviso_entra_a_la_cola_en_el_hilo_del_websocket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hilos: list[int] = []

    class ColaEspia(asyncio.Queue[dict[str, str]]):
        def put_nowait(self, item: dict[str, str]) -> None:
            hilos.append(threading.get_ident())
            super().put_nowait(item)

    async def prueba() -> None:
        notificador = NotificadorWs()
        cola = notificador.suscribir("s")
        await asyncio.to_thread(notificador.notificar, "s", {"id": "1", "texto": "hola"})
        assert await asyncio.wait_for(cola.get(), LIMITE_S) == {"id": "1", "texto": "hola"}
        notificador.desuscribir("s", cola)

    monkeypatch.setattr(asyncio, "Queue", ColaEspia)
    asyncio.run(prueba())
    assert hilos == [threading.get_ident()], "asyncio.Queue no admite otros hilos"


def test_hay_un_tope_de_trabajos_a_la_vez() -> None:
    cerrojo = threading.Lock()
    activos = maximo = 0

    def trabajo() -> None:
        nonlocal activos, maximo
        with cerrojo:
            activos += 1
            maximo = max(maximo, activos)
        time.sleep(0.02)
        with cerrojo:
            activos -= 1

    async def prueba() -> TrabajosEnHilos:
        hilos = TrabajosEnHilos(2)
        await asyncio.gather(*(hilos.ejecutar(trabajo, f"c{i % 4}") for i in range(12)))
        return hilos

    hilos = asyncio.run(prueba())
    assert maximo == 2
    assert not hilos._turnos, "no quedan turnos de conversaciones terminadas"


def test_la_espera_vence_solo_antes_de_empezar() -> None:
    def lento() -> str:
        time.sleep(0.2)
        return "listo"

    def con_error() -> None:
        raise TimeoutError("del trabajo")

    async def prueba() -> TrabajosEnHilos:
        hilos = TrabajosEnHilos(2)
        primero = asyncio.create_task(hilos.ejecutar(lento, "c", 0.05))
        await asyncio.sleep(0)
        with pytest.raises(SinTurnoError):
            await hilos.ejecutar(lento, "c", 0.05)
        assert await primero == "listo"
        with pytest.raises(TimeoutError, match="del trabajo"):
            await hilos.ejecutar(con_error, "c", 1)
        return hilos

    assert not asyncio.run(prueba())._turnos
