# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_health_sqlite.py
"""Verifica el chequeo de conectividad SQLite en /api/health (#208)."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from pydantic import SecretStr
from src.infrastructure.fastapi.app import crear_app
from src.infrastructure.settings.config import Ajustes
from src.infrastructure.sqlite.models.utiles import sqlite_disponible
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.unit.application.fakes import RelojFijo


def _ajustes(tmp_path: Path) -> Ajustes:
    return Ajustes(  # type: ignore[call-arg]
        _env_file=None,
        entorno="dev",
        ruta_base_datos=tmp_path / "datos" / "test.db",
        ruta_frontend=tmp_path / "public",
        secreto_ip=SecretStr("secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa"),
        mail_habilitado=False,
    )


def test_health_responde_200_cuando_sqlite_esta_disponible(tmp_path: Path) -> None:
    cliente = TestClient(crear_app(_ajustes(tmp_path), reloj=RelojFijo()))
    r = cliente.get("/api/health")
    assert r.status_code == 200
    assert r.json()["estado"] == "ok"


def test_health_responde_503_si_sqlite_falla_sin_exponer_detalles(
    tmp_path: Path, monkeypatch: Any
) -> None:
    repo = RepositorioSQLite(tmp_path / "datos" / "test.db")
    monkeypatch.setattr("src.infrastructure.fastapi.app.sqlite_disponible", lambda _ruta: False)
    cliente = TestClient(crear_app(_ajustes(tmp_path), repositorio=repo, reloj=RelojFijo()))
    r = cliente.get("/api/health")
    assert r.status_code == 503
    cuerpo = r.json()
    assert cuerpo["estado"] == "no_disponible"
    assert set(cuerpo.keys()) == {"estado", "commit"}


def test_sqlite_disponible_devuelve_false_si_hay_error(tmp_path: Path, monkeypatch: Any) -> None:
    ruta = tmp_path / "datos" / "test.db"
    RepositorioSQLite(ruta)
    assert sqlite_disponible(ruta) is True

    def _falla(*_args: object, **_kwargs: object) -> sqlite3.Connection:
        raise sqlite3.OperationalError("unable to open database file")

    monkeypatch.setattr("src.infrastructure.sqlite.models.utiles.sqlite3.connect", _falla)
    assert sqlite_disponible(ruta) is False
