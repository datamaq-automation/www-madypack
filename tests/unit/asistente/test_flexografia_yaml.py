# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_flexografia_yaml.py
"""Pruebas unitarias para el cargador de parámetros flexográficos."""

from __future__ import annotations

from pathlib import Path

import pytest
from src.adapters.asistente.gateways.flexografia_yaml import cargar_flexografia


def test_cargar_flexografia_del_repo() -> None:
    cfg = cargar_flexografia()
    assert cfg.lpi_defecto in cfg.lpi_presets
    assert set(cfg.angulos_por_colores) == {1, 2}
    assert len(cfg.tintas) >= 2
    assert "Kraft marrón" in cfg.sustratos
    assert "Kraft blanco" in cfg.sustratos


def test_cargar_flexografia_valida_errores(tmp_path: Path) -> None:
    ruta = tmp_path / "flexo.yaml"
    ruta.write_text("lpi_presets: []\n", encoding="utf-8")
    with pytest.raises(ValueError, match="lpi_presets"):
        cargar_flexografia(ruta)

    ruta.write_text(
        "lpi_presets: [45]\nlpi_defecto: 45\nangulos_por_colores: {1: [45], 2: [15, 75]}\n"
        "tintas:\n  - {id: negro, nombre: Negro, rgb: [300, 0, 0]}\nsustratos: {k: [1, 2, 3]}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="RGB"):
        cargar_flexografia(ruta)
