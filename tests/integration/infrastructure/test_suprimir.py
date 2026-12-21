# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_suprimir.py
"""Supresión a pedido: borra por e-mail, deja constancia sin datos personales, datos en tmp_path."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from src.infrastructure.cli import suprimir
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.integration.adapters.test_sqlite import _registro

AHORA = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
EMAIL = "ana@ejemplo.test"


def _base(ruta: Path, emails: dict[str, str]) -> None:
    repo = RepositorioSQLite(ruta, plazo_datos_meses=12)
    for clave, email in emails.items():
        base = _registro(clave)
        repo.guardar_si_nueva(replace(base, cotizacion=replace(base.cotizacion, email=email)))


def _claves(ruta: Path) -> list[str]:
    con = sqlite3.connect(ruta)
    try:
        return [f[0] for f in con.execute("SELECT clave FROM cotizaciones ORDER BY id")]
    finally:
        con.close()


def test_borra_todas_las_de_la_persona_sin_distinguir_mayusculas(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": EMAIL, "b": " ANA@Ejemplo.test ", "c": "otra@ejemplo.test"})

    r = suprimir.suprimir_persona(ruta, EMAIL, AHORA, False, tmp_path / "sin-respaldos")

    assert r.cotizaciones == 2
    assert _claves(ruta) == ["c"]


def test_simular_cuenta_y_no_toca_nada(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": EMAIL})

    r = suprimir.suprimir_persona(ruta, EMAIL, AHORA, True, tmp_path)

    assert (r.cotizaciones, r.simulado) == (1, True)
    assert _claves(ruta) == ["a"]


def test_la_constancia_no_guarda_datos_personales(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": EMAIL})
    suprimir.suprimir_persona(ruta, EMAIL, AHORA, False, tmp_path)

    con = sqlite3.connect(ruta)
    filas = con.execute("SELECT suprimida_en, cotizaciones FROM supresiones").fetchall()
    con.close()
    assert filas == [(AHORA.isoformat(), 1)]
    assert EMAIL.encode() not in ruta.read_bytes()


def test_sin_coincidencias_no_crea_constancia(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": "otra@ejemplo.test"})
    r = suprimir.suprimir_persona(ruta, EMAIL, AHORA, False, tmp_path)
    assert r.cotizaciones == 0
    con = sqlite3.connect(ruta)
    tablas = {f[0] for f in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    con.close()
    assert "supresiones" not in tablas


def test_cuenta_los_respaldos_que_pueden_conservar_la_fila(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": EMAIL})
    respaldos = tmp_path / "respaldos"
    respaldos.mkdir()
    (respaldos / "madypack-20260101-030000.db").write_bytes(b"x")
    (respaldos / "otro.txt").write_bytes(b"x")
    r = suprimir.suprimir_persona(ruta, EMAIL, AHORA, True, respaldos)
    assert r.respaldos_con_copia == 1


def test_main_no_imprime_el_email(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": EMAIL})
    codigo = suprimir.main(["--email", EMAIL, "--db", str(ruta), "--respaldos", str(tmp_path)])
    salida = capsys.readouterr().out
    assert codigo == 0
    assert "borradas: 1" in salida
    assert EMAIL not in salida


def test_main_con_base_inexistente_falla(tmp_path: Path) -> None:
    assert suprimir.main(["--email", EMAIL, "--db", str(tmp_path / "no.db")]) == 1
