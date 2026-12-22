# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_estado_chatwoot_sqlite.py
"""Base compartida del estado de Chatwoot: WAL, espera ante bloqueo, escritura concurrente desde
dos procesos, migración de tablas antiguas y purga por antigüedad."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from src.domain.asistente.value_objects import MensajeOperador
from src.infrastructure.sqlite.repositories import chatwoot as estado_sqlite
from src.infrastructure.sqlite.repositories.chatwoot import (
    AlmacenEstadosBotSQLite,
    EstadoChatwootSQLite,
    purgar_estado_chatwoot,
)

RAIZ = Path(__file__).resolve().parents[3]
AHORA = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
CORTE_12_MESES = datetime(2025, 12, 16, 12, 0, tzinfo=UTC)


def _modo_journal(ruta: Path) -> str:
    con = sqlite3.connect(ruta)
    try:
        return str(con.execute("PRAGMA journal_mode").fetchone()[0])
    finally:
        con.close()


def test_la_base_queda_en_wal_y_con_espera_ante_bloqueo(tmp_path: Path) -> None:
    ruta = tmp_path / "asistente.sqlite"
    estado = EstadoChatwootSQLite(ruta)
    estado.encolar("s", MensajeOperador(id="m", conversacion_id="s", contenido="hola"))
    assert _modo_journal(ruta) == "wal"
    for archivo in (ruta, ruta.with_name(ruta.name + "-wal")):
        if archivo.exists():  # con WAL, las escrituras van al -wal hasta el checkpoint
            assert archivo.stat().st_mode & 0o077 == 0  # 0600: la base tiene datos personales
    con = estado_sqlite._conectar(ruta)
    try:
        assert con.execute("PRAGMA busy_timeout").fetchone()[0] == 10_000
    finally:
        con.close()


def test_una_base_anterior_gana_la_columna_de_fecha_y_sus_filas_vencen(tmp_path: Path) -> None:
    ruta = tmp_path / "asistente.sqlite"
    con = sqlite3.connect(ruta)
    con.executescript(
        """
        CREATE TABLE asistente_bot_estados (remota_id TEXT PRIMARY KEY, datos TEXT NOT NULL);
        INSERT INTO asistente_bot_estados VALUES ('562', '{"motor": "m"}');
        """
    )
    con.commit()
    con.close()

    AlmacenEstadosBotSQLite(ruta)  # migra
    con = sqlite3.connect(ruta)
    columnas = {fila[1] for fila in con.execute("PRAGMA table_info(asistente_bot_estados)")}
    fila = con.execute("SELECT actualizado_en FROM asistente_bot_estados").fetchone()
    con.close()
    assert "actualizado_en" in columnas
    assert fila[0] == ""  # sin fecha: la purga la considera vencida


_ESCRITOR = """
import sys
from pathlib import Path
from src.domain.asistente.value_objects import MensajeOperador
from src.infrastructure.sqlite.repositories.chatwoot import EstadoChatwootSQLite

estado = EstadoChatwootSQLite(Path(sys.argv[1]))
for i in range({n}):
    mensaje = MensajeOperador(id=sys.argv[2] + str(i), conversacion_id="sesion-1", contenido="x")
    assert estado.encolar("sesion-1", mensaje)
"""


def test_dos_procesos_escriben_la_misma_base_sin_perder_filas(tmp_path: Path) -> None:
    ruta = tmp_path / "asistente.sqlite"
    EstadoChatwootSQLite(ruta)  # crea la base una vez, antes de que compitan
    entorno = {**os.environ, "PYTHONPATH": str(RAIZ)}
    script = _ESCRITOR.format(n=300)
    procesos = [
        subprocess.Popen(
            [sys.executable, "-c", script, str(ruta), prefijo],
            env=entorno,
            stderr=subprocess.PIPE,
            text=True,
        )
        for prefijo in ("a-", "b-")
    ]
    errores = [p.communicate(timeout=120)[1] for p in procesos]
    assert [p.returncode for p in procesos] == [0, 0], errores
    mensajes, total = EstadoChatwootSQLite(ruta).entrantes("sesion-1", 0)
    assert total == 600
    assert len({m.id for m in mensajes}) == 600  # ningún mensaje duplicado ni perdido


def _fijar_fecha(ruta: Path, tabla: str, clave: str, fecha: datetime | str) -> None:
    valor = fecha.isoformat() if isinstance(fecha, datetime) else fecha
    con = sqlite3.connect(ruta)
    columna = {
        "asistente_bot_estados": "remota_id",
        "asistente_chatwoot_entrantes": "mensaje_id",
    }[tabla]
    con.execute(
        f"UPDATE {tabla} SET actualizado_en = ? WHERE {columna} = ?",
        (valor, clave),
    )
    con.commit()
    con.close()


def test_la_purga_borra_el_estado_del_bot_a_los_7_dias_y_los_datos_a_los_12_meses(
    tmp_path: Path,
) -> None:
    ruta = tmp_path / "asistente.sqlite"
    estado = EstadoChatwootSQLite(ruta)
    bot = AlmacenEstadosBotSQLite(ruta)
    estado.encolar("s", MensajeOperador(id="viejo", conversacion_id="s", contenido="hola"))
    estado.encolar("s", MensajeOperador(id="reciente", conversacion_id="s", contenido="hola"))
    estado.vincular("s", "562", "src")
    bot.guardar("562", {"motor": "m"})
    bot.guardar("563", {"motor": "n"})

    _fijar_fecha(ruta, "asistente_chatwoot_entrantes", "viejo", AHORA - timedelta(days=400))
    _fijar_fecha(ruta, "asistente_chatwoot_entrantes", "reciente", AHORA - timedelta(days=30))
    _fijar_fecha(ruta, "asistente_bot_estados", "562", AHORA - timedelta(days=8))
    _fijar_fecha(ruta, "asistente_bot_estados", "563", AHORA - timedelta(days=3))

    simulado = purgar_estado_chatwoot(ruta, AHORA, CORTE_12_MESES, simular=True)
    assert simulado == 2  # el mensaje de 400 días y el estado de 8 días
    assert purgar_estado_chatwoot(ruta, AHORA, CORTE_12_MESES, simular=False) == 2

    con = sqlite3.connect(ruta)
    entrantes = [f[0] for f in con.execute("SELECT mensaje_id FROM asistente_chatwoot_entrantes")]
    estados = [f[0] for f in con.execute("SELECT remota_id FROM asistente_bot_estados")]
    con.close()
    assert entrantes == ["reciente"]
    assert estados == ["563"]


def test_la_purga_no_falla_si_la_base_no_tiene_estas_tablas(tmp_path: Path) -> None:
    ruta = tmp_path / "vieja.sqlite"
    sqlite3.connect(ruta).close()
    assert purgar_estado_chatwoot(ruta, AHORA, CORTE_12_MESES, simular=False) == 0
    assert (
        purgar_estado_chatwoot(tmp_path / "no-existe.sqlite", AHORA, CORTE_12_MESES, simular=False)
        == 0
    )


_ESQUEMA_ANTERIOR = """
CREATE TABLE asistente_chatwoot_vinculos (
    sesion_id TEXT PRIMARY KEY, remota_id TEXT NOT NULL UNIQUE, source_id TEXT NOT NULL);
CREATE TABLE asistente_chatwoot_entrantes (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sesion_id TEXT NOT NULL,
    mensaje_id TEXT NOT NULL UNIQUE, contenido TEXT NOT NULL);
CREATE TABLE asistente_bot_estados (remota_id TEXT PRIMARY KEY, datos TEXT NOT NULL);
CREATE TABLE asistente_contadores (clave TEXT PRIMARY KEY, valor INTEGER NOT NULL);
"""


def test_varios_procesos_migran_a_la_vez_una_base_del_esquema_anterior(tmp_path: Path) -> None:
    """Regresión: dos workers arrancaban sobre la base de staging y uno fallaba con
    «duplicate column name: actualizado_en» al agregar la columna dos veces."""
    ruta = tmp_path / "anterior.sqlite"
    con = sqlite3.connect(ruta)
    con.executescript(_ESQUEMA_ANTERIOR)
    con.commit()
    con.close()

    entorno = {**os.environ, "PYTHONPATH": str(RAIZ)}
    script = (
        "import sys\nfrom pathlib import Path\n"
        "from src.infrastructure.sqlite.repositories.chatwoot import EstadoChatwootSQLite\n"
        "EstadoChatwootSQLite(Path(sys.argv[1]))\n"
    )
    procesos = [
        subprocess.Popen(
            [sys.executable, "-c", script, str(ruta)],
            env=entorno,
            stderr=subprocess.PIPE,
            text=True,
        )
        for _ in range(8)
    ]
    errores = [p.communicate(timeout=120)[1] for p in procesos]
    assert [p.returncode for p in procesos] == [0] * 8, errores

    con = sqlite3.connect(ruta)
    for tabla in (
        "asistente_chatwoot_vinculos",
        "asistente_chatwoot_entrantes",
        "asistente_bot_estados",
    ):
        columnas = {fila[1] for fila in con.execute(f"PRAGMA table_info({tabla})")}
        assert "actualizado_en" in columnas, tabla
    con.close()
