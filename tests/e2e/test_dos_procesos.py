# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/e2e/test_dos_procesos.py
"""Punta a punta con uvicorn real: 2 workers, base SQLite temporal y un SMTP de prueba.

Verifica, entre procesos: el límite de 6 por hora (la séptima da 429), la idempotencia (los
duplicados no crean filas ni mandan mails otra vez), que no hay errores de base bloqueada y que
los mails salen. Tarda unos segundos; si creciera, marcar con @pytest.mark.lento."""

from __future__ import annotations

import os
import socket
import sqlite3
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest

from tests.e2e.smtp_stub import SmtpStub

BACKEND = Path(__file__).resolve().parents[2]
SECRETO = "secreto-e2e-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaaaaaa"
FORMULARIO = {
    "nombre": "Ana Ficticia",
    "email": "ana@ejemplo.test",
    "empresa": "",
    "celular": "",
    "bolsas[0][cantidad]": "2000",
    "bolsas[0][medida]": "",
    "bolsas[0][manija]": "",
    "bolsas[0][papel]": "",
    "bolsas[0][logo]": "",
    "mensaje": "",
    "novedades": "Sí",
    "web": "",
    "t": "5000",
}
JSON = {"Accept": "application/json"}


def _pendientes(base: Path) -> int:
    with sqlite3.connect(base) as con:
        return int(
            con.execute(
                "SELECT COUNT(*) FROM cotizaciones WHERE estado_mail <> 'enviado'"
            ).fetchone()[0]
        )


def _esperar_hasta(condicion: Callable[[], bool], tope: float = 15.0) -> bool:
    fin = time.monotonic() + tope
    while time.monotonic() < fin:
        if condicion():
            return True
        time.sleep(0.2)
    return condicion()


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
def entorno(tmp_path: Path) -> Iterator[dict[str, object]]:
    smtp = SmtpStub()
    smtp.arrancar()
    puerto = _puerto_libre()
    base = tmp_path / "madypack.db"
    registro = tmp_path / "uvicorn.log"
    variables = {
        **os.environ,
        # Aislamiento: la app no lee backend/.env; con una ruta inexistente solo usa variables.
        "MADY_ARCHIVO_ENV": str(tmp_path / "no-existe.env"),
        "PYTHONPATH": str(BACKEND),
        "ENTORNO": "prod",
        "SECRETO_IP": SECRETO,
        "SERVIR_FRONTEND": "false",
        "RUTA_BASE_DATOS": str(base),
        "CONFIAR_PROXY": "false",
        "LIMITE_ENVIOS_HORA": "6",
        "TIEMPO_MINIMO_MS": "3000",
        "IDEMPOTENCIA_VENTANA_SEG": "600",
        "MAIL_HABILITADO": "true",
        "MAIL_CONFIRMACION": "true",
        "MAIL_REMITENTE": "cotizacion@ejemplo.test",
        "MAIL_DESTINO": "contacto@ejemplo.test",
        "MAIL_RESPUESTAS": "cotizacion@ejemplo.test",
        "SMTP_HOST": "127.0.0.1",
        "SMTP_PUERTO": str(smtp.puerto),
        "SMTP_USUARIO": "",
        "SMTP_CONTRASENA": "",
        "SMTP_STARTTLS": "false",
    }
    with registro.open("wb") as log:
        proceso = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "src.infrastructure.fastapi.app:crear_app_desde_entorno",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(puerto),
                "--workers",
                "2",
            ],
            cwd=BACKEND,
            env=variables,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        url = f"http://127.0.0.1:{puerto}"
        try:
            _esperar(url)
            _esperar_workers(registro, cantidad=2)
            yield {"url": url, "smtp": smtp, "base": base, "log": registro}
        finally:
            proceso.terminate()
            proceso.wait(timeout=15)
            smtp.shutdown()
            smtp.server_close()


def _esperar(url: str) -> None:
    limite = time.monotonic() + 30
    while time.monotonic() < limite:
        try:
            if httpx.get(f"{url}/api/health", timeout=1).status_code == 200:
                return
        except httpx.HTTPError:
            time.sleep(0.2)
    raise AssertionError("uvicorn no respondió en 30 s")


def _esperar_workers(log: Path, cantidad: int) -> None:
    """/api/health responde en cuanto arranca el primer worker: el resto puede escribir su
    'Started server process' un instante después. Se espera a que estén todos en el log."""
    limite = time.monotonic() + 30
    while time.monotonic() < limite:
        texto = log.read_text(encoding="utf-8", errors="replace")
        if texto.count("Started server process") >= cantidad:
            return
        time.sleep(0.2)
    raise AssertionError(f"no arrancaron los {cantidad} workers en 30 s")


def _enviar(url: str, ruta: str, datos: dict[str, str]) -> int:
    respuesta = httpx.post(f"{url}{ruta}", data=datos, headers=JSON, timeout=30)
    return respuesta.status_code


def test_limite_idempotencia_y_mails_entre_dos_workers(entorno: dict[str, object]) -> None:
    url = str(entorno["url"])
    smtp: SmtpStub = entorno["smtp"]  # type: ignore[assignment]
    base = Path(str(entorno["base"]))
    log = Path(str(entorno["log"]))

    ruta = "/api/cotizaciones"
    # Fase 1: 3 peticiones IDÉNTICAS a la vez. Una fila, un juego de mails.
    with ThreadPoolExecutor(max_workers=3) as pool:
        codigos = list(pool.map(lambda _: _enviar(url, ruta, FORMULARIO), range(3)))
    assert codigos == [200, 200, 200]

    # Fase 2: 3 distintas, a la vez. Con la de fase 1 suman 6: todas pasan.
    distintos = [{**FORMULARIO, "email": f"persona{i}@ejemplo.test"} for i in range(3)]
    with ThreadPoolExecutor(max_workers=3) as pool:
        codigos = list(pool.map(lambda i: _enviar(url, ruta, distintos[i]), range(3)))
    assert codigos == [200, 200, 200]

    # Fase 3: la séptima IP-hora supera el límite de 6: 429.
    assert _enviar(url, ruta, {**FORMULARIO, "email": "sexta@ejemplo.test"}) == 429

    # Los mails salen en segundo plano (#179): se espera a que lleguen, con tope, antes de contar.
    _esperar_hasta(lambda: smtp.mensajes >= 8 and _pendientes(base) == 0)

    # Base: 4 cotizaciones (1 idéntica + 3 distintas), no 7.
    with sqlite3.connect(base) as con:
        filas = con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0]
        pendientes = con.execute(
            "SELECT COUNT(*) FROM cotizaciones WHERE estado_mail <> 'enviado'"
        ).fetchone()[0]
    assert filas == 4
    assert pendientes == 0

    # Mails: 4 cotizaciones x (MadyPack + confirmación) = 8 envíos, ni uno más por duplicado.
    assert smtp.mensajes == 8, f"mensajes SMTP: {smtp.mensajes}"

    # Procesos y errores: dos workers vivos y ningún "database is locked" ni 500 en el log.
    texto = log.read_text(encoding="utf-8", errors="replace")
    assert texto.count("Started server process") == 2
    assert "database is locked" not in texto
    assert " 500 " not in texto
