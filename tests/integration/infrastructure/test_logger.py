# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_logger.py
"""Pruebas de la configuración centralizada de logging."""

from __future__ import annotations

import logging

from src.infrastructure.settings.logger import (
    FORMATO_LOG,
    FiltroAssetsDev,
    FormateadorConsolaDev,
    configurar_logging,
    resolver_nivel,
)


def test_resolver_nivel_acepta_minusculas_y_recae_en_info() -> None:
    assert resolver_nivel("debug") == logging.DEBUG
    assert resolver_nivel(" WARNING ") == logging.WARNING
    assert resolver_nivel("desconocido") == logging.INFO


def test_configurar_logging_invoca_basic_config(monkeypatch: object) -> None:
    llamadas: list[dict[str, object]] = []

    def falso_basic_config(**kwargs: object) -> None:
        llamadas.append(kwargs)

    import pytest

    assert isinstance(monkeypatch, pytest.MonkeyPatch)
    monkeypatch.setattr(logging, "basicConfig", falso_basic_config)
    configurar_logging("error")
    assert llamadas == [{"level": logging.ERROR, "format": FORMATO_LOG}]


def test_filtro_assets_dev_silencia_solo_get_assets_200_y_304() -> None:
    filtro = FiltroAssetsDev()

    def _rec(msg: str) -> logging.LogRecord:
        return logging.LogRecord("uvicorn.access", logging.INFO, "", 0, msg, (), None)

    assert not filtro.filter(_rec('127.0.0.1 - "GET /assets/css/a.css HTTP/1.1" 304'))
    assert not filtro.filter(_rec('127.0.0.1 - "GET /assets/js/a.js HTTP/1.1" 200'))
    assert filtro.filter(_rec('127.0.0.1 - "POST /api/asistente/conversaciones HTTP/1.1" 200'))
    assert filtro.filter(_rec('127.0.0.1 - "GET /assets/no.css HTTP/1.1" 404'))


def test_formateador_consola_dev_con_y_sin_color() -> None:
    reg = logging.LogRecord(
        "asistente.api", logging.INFO, "", 0, "asistente turno sesion=%s", ("abc",), None
    )
    reg_warn = logging.LogRecord("cotizaciones", logging.WARNING, "", 0, "aviso", (), None)
    plano = FormateadorConsolaDev(usar_color=False).format(reg)
    plano_warn = FormateadorConsolaDev(usar_color=False).format(reg_warn)
    color = FormateadorConsolaDev(usar_color=True).format(reg)
    assert "\033[" not in plano
    assert "INFO    asistente.api   [-           ]" in plano
    assert "WARNING cotizaciones    [-           ]" in plano_warn
    assert "sesion=abc" in plano
    assert "\033[" in color
    assert "abc" in color


def test_configurar_logging_dev_unifica_uvicorn_access() -> None:
    acceso = logging.getLogger("uvicorn.access")
    manejador = logging.StreamHandler()
    acceso.addHandler(manejador)
    try:
        configurar_logging("INFO", entorno="dev", silenciar_assets=True, stream_tty=False)
        assert isinstance(manejador.formatter, FormateadorConsolaDev)
        assert any(isinstance(f, FiltroAssetsDev) for f in acceso.filters)
    finally:
        acceso.removeHandler(manejador)
