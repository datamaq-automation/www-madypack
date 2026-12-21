# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/test_parametros_no_versionados.py
"""Los parámetros reales de costos y márgenes no pueden entrar al repo por accidente."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
CLAVES = re.compile(r"precio_del_kilo|costo_hora_variable|costo_manija_por_bolsa|margen\s*:")


def _versionados() -> list[Path]:
    if shutil.which("git") is None or not (RAIZ / ".git").exists():
        pytest.skip("sin repositorio git (por ejemplo, el paquete del release)")
    salida = subprocess.run(
        ["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True
    ).stdout
    return [RAIZ / linea for linea in salida.splitlines()]


def test_ningun_archivo_de_parametros_versionado_es_real() -> None:
    for archivo in _versionados():
        if "parametros-costos" in archivo.name and archivo.suffix in {".yaml", ".yml"}:
            assert archivo.name == "parametros-costos.ejemplo.yaml", archivo.name
            contenido = archivo.read_text(encoding="utf-8")
            valores = re.findall(r":\s*([^\s#{}\[\],]+)\s*(?:#|$|,|})", contenido)
            numericos = [v for v in valores if re.fullmatch(r"[0-9.]+", v)]
            assert not numericos, "el ejemplo no puede tener números reales"


def test_los_yaml_con_claves_de_costos_son_solo_el_ejemplo() -> None:
    for archivo in _versionados():
        if archivo.suffix in {".yaml", ".yml"} and CLAVES.search(archivo.read_text("utf-8")):
            assert archivo.name == "parametros-costos.ejemplo.yaml", archivo.name


def test_el_gitignore_cubre_el_archivo_real() -> None:
    gitignore = (RAIZ / ".gitignore").read_text(encoding="utf-8")
    assert "parametros-costos*.yaml" in gitignore
