# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_repositorio_sqlite.py
"""Adaptador SQLite de conversaciones del asistente (SPEC 20, PR 9b)."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from src.domain.asistente.entities import Conversacion
from src.domain.asistente.value_objects import Slots
from src.infrastructure.sqlite.repositories.asistente import RepositorioConversacionesSQLite

MOMENTO = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
PLAZO = timedelta(days=365)


def _repo(tmp_path: Path) -> RepositorioConversacionesSQLite:
    return RepositorioConversacionesSQLite(tmp_path / "datos" / "base.db", lambda m: m + PLAZO)


def test_guarda_y_recupera_una_conversacion_completa(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    conversacion = Conversacion(
        estado="contacto",
        slots=Slots(cantidad=2000, medida="22 x 10 x 30 cm", papel="Kraft blanco", colores=2),
        fallos=1,
        precio=Decimal("123400.00"),
    )
    repo.guardar("abc", conversacion, MOMENTO)
    assert repo.obtener("abc") == conversacion


def test_conserva_conflictos_y_motivo(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    conversacion = Conversacion(
        estado="derivada", slots=Slots(conflictos=("papel",)), motivo_derivacion="no_entiende"
    )
    repo.guardar("x", conversacion, MOMENTO)
    assert repo.obtener("x") == conversacion


def test_guardar_otra_vez_reemplaza_sin_cambiar_la_creacion(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    repo.guardar("abc", Conversacion(), MOMENTO)
    repo.guardar("abc", Conversacion(estado="pedido"), MOMENTO + timedelta(minutes=5))
    assert repo.obtener("abc") == Conversacion(estado="pedido")
    with sqlite3.connect(tmp_path / "datos" / "base.db") as con:
        creada, actualizada = con.execute(
            "SELECT creada_en, actualizada_en FROM asistente_conversaciones"
        ).fetchone()
    assert (creada, actualizada) == (
        MOMENTO.isoformat(),
        (MOMENTO + timedelta(minutes=5)).isoformat(),
    )


def test_un_id_desconocido_da_none(tmp_path: Path) -> None:
    assert _repo(tmp_path).obtener("no-existe") is None


def test_los_no_entendidos_se_guardan_sin_id_de_conversacion(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    repo.registrar_no_entendido("mi numero es <telefono>", MOMENTO)
    with sqlite3.connect(tmp_path / "datos" / "base.db") as con:
        columnas = [c[1] for c in con.execute("PRAGMA table_info(asistente_no_entendidos)")]
        filas = con.execute("SELECT texto FROM asistente_no_entendidos").fetchall()
    assert columnas == ["id", "texto", "creado_en", "retencion_hasta"]
    assert filas == [("mi numero es <telefono>",)]


def test_purgar_borra_solo_lo_vencido(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    repo.guardar("vieja", Conversacion(), MOMENTO - PLAZO - timedelta(days=1))
    repo.guardar("nueva", Conversacion(), MOMENTO)
    repo.registrar_no_entendido("viejo", MOMENTO - PLAZO - timedelta(days=1))
    repo.registrar_no_entendido("nuevo", MOMENTO)
    assert repo.purgar(MOMENTO) == 2
    assert repo.obtener("vieja") is None
    assert repo.obtener("nueva") is not None
    with sqlite3.connect(tmp_path / "datos" / "base.db") as con:
        assert con.execute("SELECT texto FROM asistente_no_entendidos").fetchall() == [("nuevo",)]


def test_crear_dos_veces_sobre_la_misma_base_no_falla(tmp_path: Path) -> None:
    _repo(tmp_path).guardar("abc", Conversacion(), MOMENTO)
    assert _repo(tmp_path).obtener("abc") == Conversacion()
