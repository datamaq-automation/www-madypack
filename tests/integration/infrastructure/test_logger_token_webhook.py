# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_logger_token_webhook.py
"""El token del webhook de Chatwoot no aparece en ningún log (uvicorn.access ni logs propios)."""

from __future__ import annotations

import io
import logging
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.adapters.asistente.gateways.chatwoot_memoria import BuzonChatwootMemoriaGateway
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.entities import Conversacion
from src.domain.asistente.value_objects import Slots
from src.infrastructure.fastapi.routers.asistente.api import crear_router_asistente
from src.infrastructure.settings.logger import FiltroTokenWebhook, configurar_logging

from tests.unit.catalogo.vigente import CATALOGO

TOKEN = "token-secreto-de-prueba-0123456789abcdef"


def test_filtro_enmascara_el_token_en_la_linea_de_acceso_de_uvicorn() -> None:
    flujo = io.StringIO()
    manejador = logging.StreamHandler(flujo)
    manejador.addFilter(FiltroTokenWebhook())
    registro = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("203.0.113.9:5000", "POST", f"/api/asistente/webhook/chatwoot/{TOKEN}", "1.1", 401),
        None,
    )
    manejador.handle(registro)
    salida = flujo.getvalue()
    assert TOKEN not in salida
    assert '"POST /api/asistente/webhook/chatwoot/*** HTTP/1.1" 401' in salida


def test_filtro_no_toca_las_rutas_sin_token() -> None:
    registro = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("x", "GET", "/api/asistente/conversaciones/1/mensajes", "1.1", 200),
        None,
    )
    assert FiltroTokenWebhook().filter(registro) is True
    assert registro.getMessage().endswith(
        '"GET /api/asistente/conversaciones/1/mensajes HTTP/1.1" 200'
    )


def test_configurar_logging_instala_el_filtro_en_uvicorn_access() -> None:
    configurar_logging("INFO")
    filtros = logging.getLogger("uvicorn.access").filters
    assert any(isinstance(f, FiltroTokenWebhook) for f in filtros)


class _Repo:
    def __init__(self) -> None:
        self.datos: dict[str, Conversacion] = {}

    def guardar(self, id: str, conversacion: Conversacion, _momento: datetime) -> None:
        self.datos[id] = conversacion

    def obtener(self, id: str) -> Conversacion | None:
        return self.datos.get(id)

    def registrar_no_entendido(self, _mensaje: str, _momento: datetime) -> None:
        return None


class _Cotizador:
    def precio(self, _slots: Slots) -> Decimal | None:
        return None


class _Reloj:
    def ahora(self) -> datetime:
        return datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


def test_token_invalido_no_aparece_en_los_logs_propios(caplog: pytest.LogCaptureFixture) -> None:
    conversar = Conversar(_Repo(), _Cotizador(), _Reloj(), faq=None, catalogo=CATALOGO)
    app = FastAPI()
    app.include_router(
        crear_router_asistente(
            conversar,
            lambda _r, _t: None,
            {"saludo": "Hola"},
            chatwoot=BuzonChatwootMemoriaGateway(),
            secreto_webhook=TOKEN,
        )
    )
    cliente = TestClient(app)
    # La app pone el filtro en los manejadores raíz (configurar_logging); aquí, en el de caplog.
    caplog.handler.addFilter(FiltroTokenWebhook())
    with caplog.at_level(logging.DEBUG):
        assert (
            cliente.post("/api/asistente/webhook/chatwoot/otro-token", content=b"{}").status_code
            == 401
        )
        assert cliente.post(
            f"/api/asistente/webhook/chatwoot/{TOKEN}", content=b"{}"
        ).status_code in (200, 400, 422)
    for registro in caplog.records:
        assert TOKEN not in registro.getMessage(), registro.name
        assert TOKEN not in str(registro.args)


def _registro_de_acceso(ruta: str) -> logging.LogRecord:
    """Registro igual al de uvicorn.access: args es una tupla de 5 valores."""
    return logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("203.0.113.9:5000", "POST", ruta, "1.1", 401),
        None,
    )


def test_el_formateador_real_de_uvicorn_acepta_la_linea_enmascarada() -> None:
    from uvicorn.logging import AccessFormatter

    registro = _registro_de_acceso(f"/api/asistente/webhook/chatwoot/{TOKEN}")
    assert FiltroTokenWebhook().filter(registro) is True
    assert isinstance(registro.args, tuple) and len(registro.args) == 5
    salida = AccessFormatter('%(client_addr)s - "%(request_line)s" %(status_code)s').format(
        registro
    )
    assert TOKEN not in salida
    assert '"POST /api/asistente/webhook/chatwoot/*** HTTP/1.1" 401' in salida


def test_un_log_de_la_app_con_el_token_en_el_mensaje_tambien_se_enmascara() -> None:
    registro = logging.LogRecord(
        "asistente",
        logging.INFO,
        __file__,
        1,
        f"ruta /api/asistente/webhook/chatwoot/{TOKEN}",
        (),
        None,
    )
    assert FiltroTokenWebhook().filter(registro) is True
    assert TOKEN not in registro.getMessage()
