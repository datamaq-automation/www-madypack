# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_clics_whatsapp.py
"""Clics a WhatsApp (SPEC 20): conteo agregado por día y canal, sin datos personales."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from src.application.cotizaciones.use_cases.clics_whatsapp import ContarClicWhatsappUseCase
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.integration.api.test_rutas import _cliente
from tests.unit.application.fakes import RelojFijo


def _clics(ruta: Path) -> list[tuple[Any, ...]]:
    with sqlite3.connect(ruta) as con:
        return con.execute("SELECT canal, cantidad FROM clics_whatsapp ORDER BY canal").fetchall()


def test_cada_get_cuenta_un_clic_por_canal_y_redirige(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    for consulta in ("", "?utm_source=google&gclid=abc", "?utm_source=instagram", ""):
        respuesta = cliente.get(f"/api/whatsapp{consulta}", follow_redirects=False)
        assert respuesta.status_code == 302
        assert respuesta.headers["location"].startswith("https://")
    assert _clics(ajustes.ruta_base_datos) == [("directo", 2), ("google_ads", 1), ("meta", 1)]


def test_head_no_cuenta(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    assert cliente.head("/api/whatsapp", follow_redirects=False).status_code == 302
    assert _clics(ajustes.ruta_base_datos) == []


def test_la_tabla_no_guarda_ip_ni_contenido(tmp_path: Path) -> None:
    _cliente(tmp_path)[0].get("/api/whatsapp?utm_source=x", follow_redirects=False)
    ruta = tmp_path / "datos" / "test.db"
    with sqlite3.connect(ruta) as con:
        columnas = [f[1] for f in con.execute("PRAGMA table_info(clics_whatsapp)")]
    assert columnas == ["dia", "canal", "cantidad"]


class _RepoRoto:
    def contar_clic_whatsapp(self, canal: str, momento: datetime) -> None:
        raise sqlite3.OperationalError("database is locked")


def test_si_el_conteo_falla_no_lanza_y_devuelve_el_canal() -> None:
    caso = ContarClicWhatsappUseCase(_RepoRoto(), RelojFijo())  # type: ignore[arg-type]
    assert caso.execute("", "", "") == "directo"


def test_los_parametros_largos_se_recortan(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "madypack.db")
    canal = ContarClicWhatsappUseCase(repo, RelojFijo()).execute("x" * 10_000, "cpc" * 5_000, "")
    assert canal == "otro"
    assert _clics(tmp_path / "madypack.db") == [("otro", 1)]
