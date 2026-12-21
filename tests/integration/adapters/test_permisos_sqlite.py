# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_permisos_sqlite.py
"""La base SQLite tiene datos personales: queda con modo 0600 (#2 de la tanda de seguridad)."""

from __future__ import annotations

import os
import stat
from datetime import UTC, datetime
from pathlib import Path

from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite


def _modo(ruta: Path) -> int:
    return stat.S_IMODE(os.stat(ruta).st_mode)


def test_base_nueva_nace_con_modo_600(tmp_path: Path) -> None:
    ruta = tmp_path / "datos" / "madypack.db"
    RepositorioSQLite(ruta)
    assert _modo(ruta) == 0o600


def test_directorio_preexistente_abierto_pasa_a_0700(tmp_path: Path) -> None:
    directorio = tmp_path / "datos"
    directorio.mkdir()
    os.chmod(directorio, 0o755)  # como el directorio que crea systemd o un mkdir a mano
    RepositorioSQLite(directorio / "madypack.db")
    assert _modo(directorio) == 0o700


def test_directorio_nuevo_nace_0700_y_uno_ya_cerrado_no_cambia(tmp_path: Path) -> None:
    nuevo = tmp_path / "nuevo"
    RepositorioSQLite(nuevo / "madypack.db")
    assert _modo(nuevo) == 0o700
    RepositorioSQLite(nuevo / "madypack.db")
    assert _modo(nuevo) == 0o700


def test_base_preexistente_con_0644_pasa_a_0600_y_conserva_los_datos(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    repo = RepositorioSQLite(ruta)
    repo.registrar_intento_y_contar("h", _ahora(), _ahora())
    os.chmod(ruta, 0o644)  # como la base que se creó en el servidor
    RepositorioSQLite(ruta)  # abrirla corrige el modo
    assert _modo(ruta) == 0o600
    assert RepositorioSQLite(ruta).registrar_intento_y_contar("h", _ahora(), _ahora()) == 2


def test_wal_y_shm_preexistentes_tambien_se_corrigen(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    repo = RepositorioSQLite(ruta)
    # Una conexión abierta con escrituras mantiene vivos -wal y -shm, como en una base en uso.
    abierta = repo._conectar()
    # Una lectura mantiene vivos -wal y -shm aunque el recolector de basura cierre otras conexiones.
    abierta.execute("SELECT count(*) FROM sqlite_master").fetchone()
    try:
        repo.registrar_intento_y_contar("h", _ahora(), _ahora())
        extras = (ruta.with_name(ruta.name + "-wal"), ruta.with_name(ruta.name + "-shm"))
        for extra in extras:
            assert extra.exists(), extra
            os.chmod(extra, 0o644)
        RepositorioSQLite(ruta)
        for extra in extras:
            assert _modo(extra) == 0o600, extra
    finally:
        abierta.close()


def test_carpeta_nueva_se_crea_privada(tmp_path: Path) -> None:
    carpeta = tmp_path / "nueva"
    RepositorioSQLite(carpeta / "madypack.db")
    assert _modo(carpeta) & 0o077 == 0


def _ahora() -> datetime:
    return datetime(2026, 10, 22, 12, 0, tzinfo=UTC)
