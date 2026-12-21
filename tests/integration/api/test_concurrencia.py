# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_concurrencia.py
"""Un correo lento no frena otra cotización del mismo proceso (#2)."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

import httpx
from pydantic import SecretStr
from src.domain.cotizaciones.entities import Mensaje
from src.infrastructure.fastapi.app import crear_app
from src.infrastructure.settings.config import Ajustes

from tests.unit.application.fakes import RelojFijo

JSON = {"Accept": "application/json"}

FORMULARIO = {
    "nombre": "Ana Ficticia",
    "empresa": "",
    "celular": "",
    "bolsas[0][cantidad]": "2000",
    "bolsas[0][medida]": "",
    "bolsas[0][manija]": "",
    "bolsas[0][papel]": "",
    "bolsas[0][logo]": "",
    "mensaje": "",
    "novedades": "",
    "web": "",
    "t": "5000",
}


class CorreoConUnDestinoLento:
    """Simula un SMTP lento (2 s) solo para el cliente 'lento@'."""

    def __init__(self) -> None:
        self.enviados: list[str] = []

    def enviar(self, mensaje: Mensaje) -> None:
        if mensaje.destinatario.startswith("lento@"):
            time.sleep(2)
        self.enviados.append(mensaje.destinatario)


def _ajustes(tmp_path: Path) -> Ajustes:
    return Ajustes(
        _env_file=None,  # type: ignore[call-arg]
        entorno="dev",
        ruta_base_datos=tmp_path / "madypack.db",
        ruta_frontend=tmp_path / "sin-frontend",
        secreto_ip=SecretStr("secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa"),
        mail_habilitado=True,
        smtp_host="smtp.ejemplo.test",
        mail_remitente="cotizacion@ejemplo.test",
        mail_destino="contacto@ejemplo.test",
        mail_respuestas="cotizacion@ejemplo.test",
    )


def test_cotizacion_lenta_no_frena_otra_concurrente(tmp_path: Path) -> None:
    app = crear_app(_ajustes(tmp_path), correo=CorreoConUnDestinoLento(), reloj=RelojFijo())

    async def escenario() -> tuple[float, bool]:
        transporte = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transporte, base_url="http://test") as cliente:
            lenta = asyncio.create_task(
                cliente.post(
                    "/api/cotizaciones", data={**FORMULARIO, "email": "lento@ejemplo.test"}
                )
            )
            await asyncio.sleep(0.3)  # la lenta ya está dentro del SMTP
            inicio = time.monotonic()
            rapida = await cliente.post(
                "/api/cotizaciones",
                data={**FORMULARIO, "email": "rapida@ejemplo.test"},
                headers=JSON,
            )
            duracion = time.monotonic() - inicio
            lenta_aun_pendiente = not lenta.done()
            await lenta
            assert rapida.status_code == 200
            return duracion, lenta_aun_pendiente

    duracion, lenta_aun_pendiente = asyncio.run(escenario())
    assert lenta_aun_pendiente, "la cotización lenta debía seguir en el SMTP"
    assert duracion < 1.5, f"la cotización rápida tardó {duracion:.2f} s: quedó bloqueada"
