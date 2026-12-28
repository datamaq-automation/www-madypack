# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_modo_privado_carrera.py
"""Regresión: _modo_privado no falla si el -shm desaparece entre la comprobación y el stat.

SQLite borra el -wal y el -shm al cerrar la última conexión. Otro proceso puede hacerlo justo
entre `exists()` y `stat()`. Antes, eso lanzaba FileNotFoundError al abrir el repositorio.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from src.infrastructure.sqlite.models.utiles import _modo_privado


def test_modo_privado_tolera_que_el_shm_desaparezca_entre_exists_y_stat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ruta = tmp_path / "madypack.db"
    ruta.touch(mode=0o600)
    original_stat = Path.stat
    original_exists = Path.exists

    def existe(self: Path) -> bool:
        # El -shm "existe" al comprobarlo...
        if self.name.endswith("-shm"):
            return True
        return original_exists(self)

    def stat_que_pierde_el_shm(self: Path, *args: object, **kwargs: object) -> object:
        # ...pero ya no está cuando se lo consulta.
        if self.name.endswith("-shm"):
            raise FileNotFoundError(2, "No such file or directory", str(self))
        return original_stat(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "exists", existe)
    monkeypatch.setattr(Path, "stat", stat_que_pierde_el_shm)

    _modo_privado(ruta)  # no debe lanzar


def test_modo_privado_sigue_corrigiendo_permisos_abiertos(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    ruta.touch()
    ruta.chmod(0o644)

    _modo_privado(ruta)

    assert ruta.stat().st_mode & 0o077 == 0
