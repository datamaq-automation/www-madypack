# SPDX-License-Identifier: AGPL-3.0-or-later
# scripts/tools/medir_chat_local.py
"""Banco local del chat (#538): la app real con dos procesos contra un Chatwoot y una fuente de
precios simulados en 127.0.0.1. Datos inventados; no sale nada de la máquina.

    .venv/bin/python scripts/tools/medir_chat_local.py --repeticiones 3

El simulador entrega cada evento como el Agent Bot de Chatwoot 4.20.1: corta a los 5 s sin
reenviar y, con 429 o 500, reenvía a los 3 s hasta 3 intentos. La demora se aplica a cada llamada
de la app a Chatwoot.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import itertools
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Awaitable, Callable, MutableMapping
from dataclasses import dataclass, field
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Final

RAIZ: Final = Path(__file__).resolve().parents[2]
CORTE_SEG: Final = 5.0
ESPERA_REENVIO_SEG: Final = 3.0
INTENTOS: Final = 3
ENTRE_MENSAJES_SEG: Final = 0.3
SECRETO: Final = "secreto-inventado-del-banco"
PEDIDO: Final = "2000 bolsas blancas 22x30 con manija sin logo"
CONTACTO: Final = "Ana 11 5555-0000"

_Mensaje = MutableMapping[str, Any]
_Enviar = Callable[[_Mensaje], Awaitable[None]]


def app_con_proceso() -> Callable[..., Awaitable[None]]:
    """Fábrica para uvicorn: la app de siempre, con el número de proceso en cada respuesta."""
    from src.infrastructure.fastapi.app import crear_app_desde_entorno

    app = crear_app_desde_entorno()
    marca = (b"x-proceso", str(os.getpid()).encode())

    async def envuelta(scope: _Mensaje, recibir: Any, enviar: _Enviar) -> None:
        async def marcar(mensaje: _Mensaje) -> None:
            if mensaje["type"] == "http.response.start":
                mensaje["headers"] = [*mensaje.get("headers", []), marca]
            await enviar(mensaje)

        await app(scope, recibir, marcar)

    return envuelta


class Simulador(ThreadingHTTPServer):
    """Chatwoot y xubio-api de mentira."""

    daemon_threads = True
    request_queue_size = 128

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Pedido)
        self.demora = 0.0
        self.demora_precios = 0.0
        self.publicados: dict[str, list[tuple[float, str]]] = {}
        self.etiquetas: dict[str, list[str]] = {}
        self.llamadas: Counter[str] = Counter()
        self.en_curso = 0
        self.cerrojo = threading.Lock()

    def handle_error(self, request: Any, client_address: Any) -> None:
        return None  # la app cortó antes de la respuesta: es parte de la prueba


class _Pedido(BaseHTTPRequestHandler):
    server: Simulador

    def log_message(self, format: str, *args: Any) -> None:
        return None

    def do_GET(self) -> None:
        self._atender(None)

    def do_POST(self) -> None:
        largo = int(self.headers.get("content-length", "0"))
        self._atender(json.loads(self.rfile.read(largo) or b"{}"))

    def _atender(self, cuerpo: dict[str, Any] | None) -> None:
        sim = self.server
        with sim.cerrojo:
            sim.en_curso += 1
        try:
            self._responder(self._contestar(cuerpo))
        finally:
            with sim.cerrojo:
                sim.en_curso -= 1

    def _contestar(self, cuerpo: dict[str, Any] | None) -> dict[str, Any]:
        sim = self.server
        if "/listas-precio/" in self.path:
            time.sleep(sim.demora_precios)
            sim.llamadas["precios"] += 1
            return _lista_de_precios()
        time.sleep(sim.demora)
        conversacion = re.search(r"/conversations/(\d+)", self.path)
        remota = conversacion.group(1) if conversacion else ""
        if self.path.endswith("/messages"):
            with sim.cerrojo:
                sim.llamadas["publicar"] += 1
                sim.publicados.setdefault(remota, []).append(
                    (time.monotonic(), str((cuerpo or {}).get("content")))
                )
                return {"id": sim.llamadas["publicar"]}
        if self.path.endswith("/labels"):
            sim.llamadas["etiquetar"] += 1
            sim.etiquetas[remota] = list((cuerpo or {}).get("labels", []))
            return {"payload": sim.etiquetas[remota]}
        sim.llamadas["leer"] += 1
        return {
            "status": "pending",
            "meta": {"assignee_type": None},
            "labels": sim.etiquetas.get(remota, []),
        }

    def _responder(self, datos: dict[str, Any]) -> None:
        salida = json.dumps(datos).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(salida)))
        self.end_headers()
        self.wfile.write(salida)


def _lista_de_precios() -> dict[str, Any]:
    ruta = RAIZ / "src/adapters/cotizaciones/gateways/precios/correspondencia_xubio.json"
    filas = json.loads(ruta.read_text(encoding="utf-8"))["productos"]
    items = [{"codigo": fila["sku"], "precio": 100} for fila in filas]
    return {"moneda": "ARS", "iva": 0.21, "items": items}


@dataclass
class Entrega:
    """Lo que le pasó a un mensaje del visitante visto desde Chatwoot."""

    enviado: float = 0.0
    intentos: list[tuple[int, float]] = field(default_factory=list)  # (estado; 0 = corte, seg)
    procesos: set[str] = field(default_factory=set)

    @property
    def abierta_a_persona(self) -> bool:
        """Chatwoot la saca del bot: se cortó, o se agotaron los reenvíos."""
        return self.intentos[-1][0] != 200


class Banco:
    def __init__(self, carpeta: Path) -> None:
        self.sim = Simulador()
        threading.Thread(target=self.sim.serve_forever, daemon=True).start()
        with socket.socket() as libre:
            libre.bind(("127.0.0.1", 0))
            puerto = libre.getsockname()[1]
        self.url = f"http://127.0.0.1:{puerto}"
        self.registro = carpeta / "servidor.log"
        self.ids = itertools.count(1)
        simulado = f"http://127.0.0.1:{self.sim.server_port}"
        entorno = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(carpeta),
            "PYTHONPATH": f"{RAIZ}:{Path(__file__).parent}",
            "MADY_ARCHIVO_ENV": str(carpeta / "sin-archivo"),
            "ENTORNO": "prod",
            "SECRETO_IP": "x" * 40,
            "RUTA_BASE_DATOS": str(carpeta / "banco.db"),
            "MAIL_HABILITADO": "false",
            "ES_WHATSAPP": "false",
            "CHATWOOT_URL": simulado,
            "CHATWOOT_INBOX_ID": "1",
            "CHATWOOT_WEBHOOK_SECRET": "inventado" * 4,
            "CHATWOOT_ACCOUNT_ID": "1",
            "CHATWOOT_BOT_TOKEN": "inventado",
            "CHATWOOT_AGENT_BOT_SECRET": SECRETO,
            "PRECIOS_CONSTRUCTOR": "src.infrastructure.composicion.precios:construir",
            "MADYPACK_FUENTE_PRECIOS": "xubio",
            "XUBIO_API_URL": simulado,
            "XUBIO_API_TOKEN": "inventado",
        }
        orden = [sys.executable, "-m", "uvicorn", "medir_chat_local:app_con_proceso", "--factory"]
        orden += ["--host", "127.0.0.1", "--port", str(puerto), "--workers", "2"]
        self.salida = self.registro.open("w")
        self.proceso = subprocess.Popen(
            orden, env=entorno, cwd=RAIZ, stdout=self.salida, stderr=subprocess.STDOUT
        )
        self._esperar_arranque()

    def _esperar_arranque(self) -> None:
        limite, vistos = time.monotonic() + 60, set[str]()
        while len(vistos) < 2:
            if self.proceso.poll() is not None or time.monotonic() > limite:
                raise RuntimeError(f"la app no arrancó: ver {self.registro}")
            try:
                vistos.add(self.salud()[1])
            except OSError:
                time.sleep(0.2)

    def salud(self) -> tuple[float, str]:
        desde = time.monotonic()
        with urllib.request.urlopen(f"{self.url}/api/health", timeout=15) as respuesta:
            respuesta.read()
            return time.monotonic() - desde, str(respuesta.headers.get("x-proceso"))

    def cerrar(self) -> None:
        self.proceso.terminate()
        self.proceso.wait(30)
        self.salida.close()
        self.sim.shutdown()

    def entregar(self, remota: str, texto: str) -> Entrega:
        evento = {
            "event": "message_created",
            "id": next(self.ids),
            "message_type": "incoming",
            "content": texto,
            "sender": {"id": 7},
            "conversation": {"id": int(remota), "status": "pending", "meta": {}},
        }
        cuerpo = json.dumps(evento).encode()
        entrega = Entrega(enviado=time.monotonic())
        for intento in range(INTENTOS):
            if intento:
                time.sleep(ESPERA_REENVIO_SEG)
            estado, tardo, proceso = self._pedir(cuerpo)
            entrega.intentos.append((estado, tardo))
            entrega.procesos.add(proceso)
            if estado not in (429, 500):
                break
        return entrega

    def _pedir(self, cuerpo: bytes) -> tuple[int, float, str]:
        ts = str(int(time.time()))
        firma = hmac.new(SECRETO.encode(), f"{ts}.".encode() + cuerpo, hashlib.sha256)
        cabeceras = {
            "content-type": "application/json",
            "x-chatwoot-timestamp": ts,
            "x-chatwoot-signature": f"sha256={firma.hexdigest()}",
        }
        pedido = urllib.request.Request(
            f"{self.url}/api/asistente/agent-bot", data=cuerpo, headers=cabeceras, method="POST"
        )
        desde = time.monotonic()
        try:
            with urllib.request.urlopen(pedido, timeout=CORTE_SEG) as respuesta:
                estado, proceso = respuesta.status, str(respuesta.headers.get("x-proceso"))
        except urllib.error.HTTPError as error:
            estado, proceso = error.code, str(error.headers.get("x-proceso"))
        except OSError:  # corte a los 5 s
            estado, proceso = 0, "corte"
        return estado, time.monotonic() - desde, proceso

    def esperar_quieto(self, seg: float = 2.0) -> None:
        """Lo que la app sigue haciendo después de que Chatwoot cortó también cuenta."""
        quieto, limite = time.monotonic(), time.monotonic() + 180
        while time.monotonic() - quieto < seg and time.monotonic() < limite:
            if self.sim.en_curso:
                quieto = time.monotonic()
            time.sleep(0.1)


def a_la_vez(trabajos: list[Callable[[], object]]) -> None:
    hilos = [threading.Thread(target=t) for t in trabajos]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()


def _preparar(banco: Banco, caso: str, remotas: list[str]) -> list[str]:
    """Deja cada conversación lista, con Chatwoot sin demora, y devuelve los textos a medir."""
    previos = {"primero": [], "siguiente": ["hola"], "dos": [], "cotizacion": [PEDIDO, "si"]}
    for texto in previos[caso]:
        a_la_vez([partial(banco.entregar, remota, texto) for remota in remotas])
    banco.esperar_quieto(0.5)
    medidos = {"primero": ["hola"], "siguiente": [PEDIDO], "dos": [PEDIDO, "si"]}
    return medidos.get(caso, [CONTACTO])


def escenario(banco: Banco, caso: str, cantidad: int, demora: float) -> dict[str, Any]:
    banco.sim.demora = 0.0
    remotas = [str(next(banco.ids)) for _ in range(cantidad)]
    textos = _preparar(banco, caso, remotas)
    previos = {r: len(banco.sim.publicados.get(r, [])) for r in remotas}
    banco.sim.demora = demora
    entregas: dict[str, list[Entrega]] = {r: [Entrega() for _ in textos] for r in remotas}
    salud: list[float] = []
    fin = threading.Event()

    def sondear() -> None:
        while not fin.wait(0.1):
            salud.append(banco.salud()[0])

    def conversar(remota: str, i: int, texto: str) -> None:
        time.sleep(i * ENTRE_MENSAJES_SEG)
        entregas[remota][i] = banco.entregar(remota, texto)

    sonda = threading.Thread(target=sondear)
    sonda.start()
    a_la_vez(
        [partial(conversar, r, i, t) for r in remotas for i, t in enumerate(textos)],
    )
    banco.esperar_quieto()
    fin.set()
    sonda.join()
    publicados = {r: banco.sim.publicados.get(r, [])[previos[r] :] for r in remotas}
    return resumir(entregas, publicados, salud)


def resumir(
    entregas: dict[str, list[Entrega]],
    publicados: dict[str, list[tuple[float, str]]],
    salud: list[float],
) -> dict[str, Any]:
    """Por conversación, las respuestas salen en el orden de los mensajes: la i-ésima es del i."""
    sin_respuesta = repetidas = de_mas = tarde4 = tarde5 = 0
    respuestas: list[float] = []
    for remota, mensajes in entregas.items():
        salidas = publicados[remota]
        sin_respuesta += max(0, len(mensajes) - len(salidas))
        de_mas += max(0, len(salidas) - len(mensajes))
        repetidas += len(salidas) - len({texto for _, texto in salidas})
        for mensaje, (momento, _) in zip(mensajes, salidas, strict=False):
            respuestas.append(momento - mensaje.enviado)
            tarde4 += momento - mensaje.enviado > 4
            tarde5 += momento - mensaje.enviado > 5
    formas = Counter(
        tuple(re.sub(r"https?://\S+", "", texto) for _, texto in salidas)
        for salidas in publicados.values()
    )
    todas = [e for mensajes in entregas.values() for e in mensajes]
    intentos = [i for e in todas for i in e.intentos]
    return {
        "mensajes": len(todas),
        "sin_respuesta": sin_respuesta,
        "repetidas": repetidas,
        "de_mas": de_mas,
        # Conversaciones que no recibieron lo mismo que la mayoría: otro orden u otro contenido.
        "distintas": len(publicados) - max(formas.values(), default=0),
        "respuesta_mas_4s": tarde4,
        "respuesta_mas_5s": tarde5,
        "respuesta_max_s": round(max(respuestas, default=0.0), 1),
        "pedidos_mas_4s": sum(seg > 4 for _, seg in intentos),
        "cortes_5s": sum(estado == 0 for estado, _ in intentos),
        "reenvios": len(intentos) - len(todas),
        "abiertas_a_persona": sum(e.abierta_a_persona for e in todas),
        "procesos": len({p for e in todas for p in e.procesos} - {"corte"}),
        "salud_max_ms": round(max(salud, default=0.0) * 1000),
        "salud_p95_ms": round(sorted(salud)[int(len(salud) * 0.95)] * 1000) if salud else 0,
    }


def combinar(corridas: list[dict[str, Any]]) -> dict[str, Any]:
    """Cuentas sumadas; tiempos, el peor de las repeticiones."""
    peores = ("respuesta_max_s", "salud_max_ms", "salud_p95_ms", "procesos")
    return {
        clave: (max if clave in peores else sum)(corrida[clave] for corrida in corridas)
        for clave in corridas[0]
    }


def main() -> None:
    opciones = argparse.ArgumentParser(description=__doc__)
    opciones.add_argument("--casos", default="primero,siguiente,dos,cotizacion")
    opciones.add_argument("--chats", default="1,5,10,20")
    opciones.add_argument("--demoras", default="0.1,0.5,1,3,6")
    opciones.add_argument("--demora-precios", type=float, default=0.1)
    opciones.add_argument("--repeticiones", type=int, default=1)
    pedido = opciones.parse_args()
    carpeta = Path(tempfile.mkdtemp(prefix="banco-chat-"))
    banco = Banco(carpeta)
    banco.sim.demora_precios = pedido.demora_precios
    print(f"registro del servidor: {banco.registro}", file=sys.stderr)
    try:
        matriz = itertools.product(
            pedido.casos.split(","),
            [float(d) for d in pedido.demoras.split(",")],
            [int(n) for n in pedido.chats.split(",")],
        )
        for caso, demora, cantidad in matriz:
            corridas = [
                escenario(banco, caso, cantidad, demora) for _ in range(pedido.repeticiones)
            ]
            fila = {"caso": caso, "demora_s": demora, "chats": cantidad, **combinar(corridas)}
            fila["carga_pc"] = round(os.getloadavg()[0], 1)
            print(json.dumps(fila), flush=True)
    finally:
        banco.cerrar()


if __name__ == "__main__":
    main()
