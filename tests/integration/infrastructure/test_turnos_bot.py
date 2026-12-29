# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_turnos_bot.py
"""Ids de los mensajes del Agent Bot en la base que comparten los procesos (#539)."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from src.adapters.asistente.controllers.estados_bot import (
    TurnosBotMemoriaController,
)
from src.domain.asistente.ports import TurnosBotRepository
from src.domain.asistente.value_objects import TomaDeTurno
from src.infrastructure.sqlite.repositories.chatwoot import (
    purgar_estado_chatwoot,
    suprimir_conversaciones,
)
from src.infrastructure.sqlite.repositories.turnos_bot import VENCE_SEG, TurnosBotSQLite

RAIZ = Path(__file__).resolve().parents[3]
AHORA = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
TOMADO, OCUPADO, ATENDIDO = TomaDeTurno.TOMADO, TomaDeTurno.OCUPADO, TomaDeTurno.ATENDIDO


@pytest.fixture(params=["memoria", "sqlite"])
def turnos(request: pytest.FixtureRequest, tmp_path: Path) -> TurnosBotRepository:
    if request.param == "memoria":
        return TurnosBotMemoriaController()
    return TurnosBotSQLite(tmp_path / "a.sqlite")


def test_un_mensaje_se_toma_una_vez_y_despues_queda_atendido(turnos: TurnosBotRepository) -> None:
    assert turnos.tomar("1", "m1", "a") is TOMADO
    assert turnos.tomar("1", "m1", "b") is OCUPADO
    turnos.terminar("m1", "b")  # no es su dueño: no lo cierra
    turnos.soltar("m1", "b")
    assert turnos.tomar("1", "m1", "b") is OCUPADO
    turnos.terminar("m1", "a")
    turnos.soltar("m1", "a")  # ya terminado: no se olvida
    assert turnos.tomar("1", "m1", "b") is ATENDIDO
    assert turnos.tomar("2", "m2", "b") is TOMADO


def test_un_mensaje_soltado_se_puede_volver_a_tomar(turnos: TurnosBotRepository) -> None:
    turnos.tomar("1", "m1", "a")
    turnos.soltar("m1", "a")
    assert turnos.tomar("1", "m1", "b") is TOMADO


def test_un_turno_vencido_pasa_a_otro_y_el_anterior_ya_no_lo_cierra(tmp_path: Path) -> None:
    hora = [AHORA]
    turnos = TurnosBotSQLite(tmp_path / "a.sqlite", ahora=lambda: hora[0])
    turnos.tomar("1", "m1", "a")
    hora[0] = AHORA + timedelta(seconds=VENCE_SEG)
    assert turnos.tomar("1", "m1", "b") is OCUPADO
    hora[0] += timedelta(seconds=1)
    assert turnos.tomar("1", "m1", "b") is TOMADO
    turnos.soltar("m1", "a")
    turnos.terminar("m1", "a")
    assert turnos.tomar("1", "m1", "c") is OCUPADO  # lo sigue teniendo «b»
    turnos.terminar("m1", "b")
    hora[0] += timedelta(days=1)
    assert turnos.tomar("1", "m1", "c") is ATENDIDO  # lo atendido no vence con el turno


def _correr(codigo: str, *args: str) -> subprocess.Popen[str]:
    encabezado = (
        "import os, sys\nfrom pathlib import Path\n"
        "from src.infrastructure.sqlite.repositories.turnos_bot import TurnosBotSQLite\n"
        "turnos = TurnosBotSQLite(Path(sys.argv[1]))\n"
    )
    return subprocess.Popen(
        [sys.executable, "-c", encabezado + codigo, *args],
        env={**os.environ, "PYTHONPATH": str(RAIZ)},
        stdout=subprocess.PIPE,
        text=True,
    )


def test_dos_procesos_no_toman_el_mismo_mensaje(tmp_path: Path) -> None:
    ruta = tmp_path / "a.sqlite"
    TurnosBotSQLite(ruta)
    codigo = (
        "for i in range(200):\n"
        "    if turnos.tomar('1', str(i), sys.argv[2]).value == 'tomado': print(i)\n"
    )
    procesos = [_correr(codigo, str(ruta), dueno) for dueno in ("a", "b")]
    tomados = [p.communicate(timeout=60)[0].split() for p in procesos]
    assert [p.returncode for p in procesos] == [0, 0]
    assert sorted(tomados[0] + tomados[1], key=int) == [str(i) for i in range(200)]


def test_si_el_proceso_se_corta_con_el_mensaje_tomado_se_libera_solo(tmp_path: Path) -> None:
    ruta = tmp_path / "a.sqlite"
    cortado = _correr("turnos.tomar('1', 'm1', 'a')\nos._exit(9)\n", str(ruta))
    cortado.communicate(timeout=60)
    assert cortado.returncode == 9
    assert TurnosBotSQLite(ruta).tomar("1", "m1", "b") is OCUPADO
    despues = datetime.now(UTC) + timedelta(seconds=VENCE_SEG + 1)
    assert TurnosBotSQLite(ruta, ahora=lambda: despues).tomar("1", "m1", "b") is TOMADO


def test_los_ids_se_purgan_a_los_7_dias_y_no_guardan_contenido(tmp_path: Path) -> None:
    ruta = tmp_path / "a.sqlite"
    for dias in (8, 6):
        TurnosBotSQLite(ruta, ahora=lambda d=dias: AHORA - timedelta(days=d)).tomar(  # type: ignore[misc]
            "1", f"m{dias}", "a"
        )
    assert purgar_estado_chatwoot(ruta, AHORA, AHORA, simular=True) == 1
    assert purgar_estado_chatwoot(ruta, AHORA, AHORA, simular=False) == 1
    assert _filas(ruta) == [("m6",)]
    con = sqlite3.connect(ruta)
    columnas = [f[1] for f in con.execute("PRAGMA table_info(asistente_bot_mensajes)")]
    con.close()
    assert columnas == ["mensaje_id", "remota_id", "dueno", "terminado", "actualizado_en"]


def test_la_supresion_borra_los_ids_de_esa_conversacion(tmp_path: Path) -> None:
    ruta = tmp_path / "a.sqlite"
    turnos = TurnosBotSQLite(ruta)
    turnos.tomar("1", "m1", "a")
    turnos.tomar("2", "m2", "a")
    con = sqlite3.connect(ruta)
    assert suprimir_conversaciones(con, ["1"], simular=True)[0] == 1
    assert suprimir_conversaciones(con, ["1"], simular=False)[0] == 1
    con.commit()
    con.close()
    assert _filas(ruta) == [("m2",)]


def _filas(ruta: Path) -> list[tuple[str]]:
    con = sqlite3.connect(ruta)
    try:
        return con.execute("SELECT mensaje_id FROM asistente_bot_mensajes").fetchall()
    finally:
        con.close()
