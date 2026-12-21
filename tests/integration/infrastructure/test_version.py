# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_version.py
from __future__ import annotations

from pathlib import Path

from src.infrastructure.cli.version import DESCONOCIDA, commit_desplegado

HASH = "0123456789abcdef0123456789abcdef01234567"


def test_variable_commit_tiene_prioridad(tmp_path: Path) -> None:
    (tmp_path / "VERSION").write_text("fedcba9876543210\n", encoding="utf-8")
    assert commit_desplegado(HASH, tmp_path / "VERSION") == HASH


def test_sin_variable_se_lee_el_archivo_version(tmp_path: Path) -> None:
    (tmp_path / "VERSION").write_text(HASH + "\n", encoding="utf-8")
    assert commit_desplegado("", tmp_path / "VERSION") == HASH


def test_valor_no_hexadecimal_no_se_acepta(tmp_path: Path) -> None:
    (tmp_path / "VERSION").write_text("<script>x</script>", encoding="utf-8")
    assert commit_desplegado("rm -rf /", tmp_path / "VERSION") == DESCONOCIDA


def test_sin_nada_es_desconocida(tmp_path: Path) -> None:
    assert commit_desplegado("", tmp_path / "no-existe") == DESCONOCIDA
