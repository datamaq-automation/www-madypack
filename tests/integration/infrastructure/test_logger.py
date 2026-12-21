# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_logger.py
"""Pruebas de la configuración centralizada de logging."""

from __future__ import annotations

import logging

from src.infrastructure.settings.logger import (
    FORMATO_LOG,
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
