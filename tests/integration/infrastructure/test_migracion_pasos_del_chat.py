# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_migracion_pasos_del_chat.py
"""Columna `pasos` de los mensajes del chat sobre una base anterior (#598)."""

from __future__ import annotations

import multiprocessing
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

from src.domain.asistente.value_objects import MensajeOperador
from src.infrastructure.sqlite.repositories.chatwoot import (
    EstadoChatwootSQLite,
    purgar_estado_chatwoot,
)

# El esquema de antes, con un mensaje guardado.
ANTERIOR = """
CREATE TABLE asistente_chatwoot_entrantes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    sesion_id      TEXT NOT NULL,
    mensaje_id     TEXT NOT NULL UNIQUE,
    contenido      TEXT NOT NULL,
    actualizado_en TEXT NOT NULL DEFAULT ''
);
INSERT INTO asistente_chatwoot_entrantes (sesion_id, mensaje_id, contenido, actualizado_en)
VALUES ('sesion-1', 'viejo', 'Hola', '2020-01-01T00:00:00+00:00');
"""


def _base_anterior(ruta: Path) -> Path:
    with closing(sqlite3.connect(ruta)) as con:
        con.executescript(ANTERIOR)
    return ruta


def _columnas(ruta: Path) -> list[str]:
    with closing(sqlite3.connect(ruta)) as con:
        filas = con.execute("PRAGMA table_info(asistente_chatwoot_entrantes)").fetchall()
    return [str(fila[1]) for fila in filas]


def _arrancar(ruta: Path) -> None:
    EstadoChatwootSQLite(ruta)


def test_dos_procesos_arrancan_a_la_vez_y_ninguno_falla(tmp_path: Path) -> None:
    contexto = multiprocessing.get_context("spawn")
    for vuelta in range(3):
        ruta = _base_anterior(tmp_path / f"base-{vuelta}.db")
        procesos = [contexto.Process(target=_arrancar, args=(ruta,)) for _ in range(2)]
        for proceso in procesos:
            proceso.start()
        for proceso in procesos:
            proceso.join(30)
        assert [proceso.exitcode for proceso in procesos] == [0, 0]
        assert _columnas(ruta).count("pasos") == 1


def test_una_base_anterior_conserva_sus_datos(tmp_path: Path) -> None:
    ruta = _base_anterior(tmp_path / "base.db")
    nuevos, _ = EstadoChatwootSQLite(ruta).entrantes("sesion-1", 0)
    assert [(m.id, m.contenido, m.pasos) for m in nuevos] == [("viejo", "Hola", "")]


def test_el_codigo_anterior_puede_seguir_escribiendo(tmp_path: Path) -> None:
    ruta = _base_anterior(tmp_path / "base.db")
    EstadoChatwootSQLite(ruta)
    with closing(sqlite3.connect(ruta)) as con, con:  # la inserción de antes, sin la columna
        con.execute(
            "INSERT INTO asistente_chatwoot_entrantes "
            "(sesion_id, mensaje_id, contenido, actualizado_en) VALUES ('sesion-1', 'm', 'x', '')"
        )
    nuevos, _ = EstadoChatwootSQLite(ruta).entrantes("sesion-1", 0)
    assert [m.pasos for m in nuevos] == ["", ""]


def test_el_respaldo_y_el_borrado_por_plazo_siguen_andando(tmp_path: Path) -> None:
    ruta = _base_anterior(tmp_path / "base.db")
    ahora = datetime.now(UTC)
    EstadoChatwootSQLite(ruta).encolar(
        "sesion-1", MensajeOperador("nuevo", "sesion-1", "x", "califico")
    )
    copia = tmp_path / "copia.db"
    with closing(sqlite3.connect(ruta)) as origen, closing(sqlite3.connect(copia)) as destino:
        origen.backup(destino)
    nuevos, _ = EstadoChatwootSQLite(copia).entrantes("sesion-1", 0)
    assert [m.pasos for m in nuevos] == ["", "califico"]
    corte = ahora - timedelta(days=365)
    assert purgar_estado_chatwoot(ruta, ahora, corte, simular=False) == 1
    quedan, _ = EstadoChatwootSQLite(ruta).entrantes("sesion-1", 0)
    assert [m.id for m in quedan] == ["nuevo"]
