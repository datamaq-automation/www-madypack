# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_concurrencia.py
"""Un correo lento no frena otra cotización del mismo proceso (#2)."""

from __future__ import annotations

import asyncio
import threading
from pathlib import Path

import httpx
from pydantic import SecretStr
from src.domain.cotizaciones.entities import Mensaje
from src.infrastructure.fastapi.app import crear_app
from src.infrastructure.settings.config import Ajustes

from tests.unit.application.fakes import RelojFijo

JSON = {"Accept": "application/json"}
LIMITE_S = 10  # solo se agota si la prueba va a fallar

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
    """Simula un SMTP que no termina con el cliente 'lento@' hasta que la prueba lo libera.

    Sin tiempos fijos: si la otra cotización dependiera de esta, nadie la liberaría y se agotaría
    LIMITE_S. Con el código correcto ese límite no corre, por más cargada que esté la máquina.
    """

    def __init__(self) -> None:
        self.enviados: list[str] = []
        self.entro = threading.Event()
        self.liberar = threading.Event()
        self.agotado = False

    def enviar(self, mensaje: Mensaje) -> None:
        if mensaje.destinatario.startswith("lento@"):
            self.entro.set()
            self.agotado = not self.liberar.wait(LIMITE_S)
        self.enviados.append(mensaje.destinatario)


def _ajustes(tmp_path: Path) -> Ajustes:
    return Ajustes(
        _env_file=None,  # type: ignore[call-arg]
        entorno="dev",
        ruta_base_datos=tmp_path / "madypack.db",
        ruta_frontend=tmp_path / "sin-frontend",
        secreto_ip=SecretStr("secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa"),
        mail_habilitado=True,
        mail_confirmacion=True,
        smtp_host="smtp.ejemplo.test",
        mail_remitente="cotizacion@ejemplo.test",
        mail_destino="contacto@ejemplo.test",
        mail_respuestas="cotizacion@ejemplo.test",
    )


def test_cotizacion_lenta_no_frena_otra_concurrente(tmp_path: Path) -> None:
    correo = CorreoConUnDestinoLento()
    app = crear_app(_ajustes(tmp_path), correo=correo, reloj=RelojFijo())

    async def escenario() -> None:
        transporte = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transporte, base_url="http://test") as cliente:
            lenta = asyncio.create_task(
                cliente.post(
                    "/api/cotizaciones", data={**FORMULARIO, "email": "lento@ejemplo.test"}
                )
            )
            try:
                entro = await asyncio.to_thread(correo.entro.wait, LIMITE_S)
                assert entro, "la cotización lenta no llegó al SMTP"
                rapida = await cliente.post(
                    "/api/cotizaciones",
                    data={**FORMULARIO, "email": "rapida@ejemplo.test"},
                    headers=JSON,
                )
                assert not correo.agotado, "la cotización rápida esperó a la lenta"
                assert not lenta.done(), "la cotización lenta debía seguir en el SMTP"
            finally:
                correo.liberar.set()
            assert rapida.status_code == 200
            assert (await lenta).status_code < 400

    asyncio.run(escenario())
    assert correo.enviados.index("rapida@ejemplo.test") < correo.enviados.index(
        "lento@ejemplo.test"
    )
