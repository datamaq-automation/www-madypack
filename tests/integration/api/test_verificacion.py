# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_verificacion.py
"""POST /api/cotizaciones con Turnstile: token en el formulario, 422 y orden de activación."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest
from src.adapters.cotizaciones.gateways.verificacion.turnstile import TurnstileHttpGateway
from src.infrastructure.fastapi.app import construir_verificador, crear_app
from src.infrastructure.settings.config import Ajustes

from tests.integration.api.test_rutas import JSON, _ajustes, _cliente, _envio, _filas


class _Falso:
    def __init__(self, veredicto: str) -> None:
        self.veredicto = veredicto
        self.tokens: list[str] = []

    def verificar(self, token: str, ip: str) -> str:
        self.tokens.append(token)
        return self.veredicto


def _con_verificador(monkeypatch: pytest.MonkeyPatch, veredicto: str) -> _Falso:
    falso = _Falso(veredicto)
    monkeypatch.setattr("src.infrastructure.fastapi.app.construir_verificador", lambda a: falso)
    return falso


def test_el_token_se_lee_del_campo_cf_turnstile_response(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    falso = _con_verificador(monkeypatch, "valido")
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, {"cf-turnstile-response": "tok-123"}, headers=JSON)
    assert respuesta.status_code == 200 and falso.tokens == ["tok-123"]
    assert len(_filas(ajustes)) == 1


def test_token_invalido_responde_422_verificacion_y_no_deja_registro(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _con_verificador(monkeypatch, "invalido")
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, {"cf-turnstile-response": "malo"}, headers=JSON)
    assert respuesta.status_code == 422
    assert respuesta.json() == {"ok": False, "errores": ["verificacion"]}
    assert _filas(ajustes) == []
    with sqlite3.connect(ajustes.ruta_base_datos) as con:
        assert con.execute("SELECT motivo, cantidad FROM rechazos").fetchall() == [
            ("verificacion", 1)
        ]


def test_sin_token_pero_con_verificador_se_acepta_con_tope_de_dos_por_hora(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _con_verificador(monkeypatch, "valido")
    cliente, _, _ = _cliente(tmp_path)
    codigos = [_envio(cliente, headers=JSON).status_code for _ in range(3)]
    assert codigos == [200, 200, 429]


def test_sin_secreto_todo_sigue_como_hoy(tmp_path: Path) -> None:
    """Orden de activación seguro: sin TURNSTILE_SECRET no se exige el token y el tope no baja."""
    ajustes = _ajustes(tmp_path)
    assert construir_verificador(ajustes) is None
    cliente = _cliente(tmp_path, ajustes=ajustes)[0]
    assert [_envio(cliente, headers=JSON).status_code for _ in range(5)] == [200] * 5


def test_con_secreto_se_cablea_el_verificador_de_turnstile() -> None:
    ajustes: Any = Ajustes(_env_file=None, entorno="dev", turnstile_secret="secreto-de-prueba")  # type: ignore[call-arg,arg-type]
    assert isinstance(construir_verificador(ajustes), TurnstileHttpGateway)
    assert "secreto-de-prueba" not in repr(ajustes)


def test_tope_sin_verificacion_configurable_por_entorno(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, limite_envios_hora_sin_verificacion=4)
    assert ajustes.limite_envios_hora_sin_verificacion == 4
    assert _ajustes(tmp_path).limite_envios_hora_sin_verificacion == 2
    assert crear_app(ajustes) is not None
