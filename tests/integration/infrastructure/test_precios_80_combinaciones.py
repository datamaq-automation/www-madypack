# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_precios_80_combinaciones.py
"""Las 88 combinaciones del catálogo con el costeo (SPEC 11/12): cuántas tienen precio.

Datos FICTICIOS (los de tests/presupuestador/costeo), en tmp_path. Sin precio real en el repo.
Un costo no cargado (manija o logo sin costo) deja sin precio las combinaciones que lo usan.
"""

from __future__ import annotations

import copy
import os
from pathlib import Path

import pytest
import yaml
from src.infrastructure.composicion.fuente_costo_mas_margen import precios_desde_archivo

from tests.unit.catalogo.vigente import CATALOGO
from tests.unit.presupuestador.costeo.test_costo_de_combinacion import DATOS


def _precios(tmp_path: Path, *, manija: str | None, logo: str | None):  # type: ignore[no-untyped-def]
    datos = copy.deepcopy(DATOS)
    datos["catalogo"]["costo_manija_por_bolsa"] = manija
    datos["catalogo"]["costo_logo_por_bolsa"] = logo
    datos["precios"] = {"margen": 0.3, "cantidad_de_referencia": 1000}
    ruta = tmp_path / "parametros.yaml"
    ruta.write_text(yaml.safe_dump(datos, allow_unicode=True), encoding="utf-8")
    if os.name == "posix":
        ruta.chmod(0o600)
    return precios_desde_archivo(ruta, CATALOGO).lista_de_precios(CATALOGO)


def test_hay_80_combinaciones(tmp_path: Path) -> None:
    assert len(list(CATALOGO.combinaciones())) == 88
    assert len(_precios(tmp_path, manija="1", logo="2")) == 88


@pytest.mark.skipif(os.name != "posix", reason="permisos POSIX")
def test_con_todos_los_costos_cargados_cuantas_tienen_valor(tmp_path: Path) -> None:
    precios = _precios(tmp_path, manija="1", logo="2")
    con_valor = sum(1 for p in precios.values() if p is not None)
    sin_valor = sum(1 for p in precios.values() if p is None)
    print(f"[88 combinaciones] con valor: {con_valor}, sin valor: {sin_valor}")
    assert con_valor + sin_valor == 88
    assert con_valor == CON_VALOR_CON_TODO_CARGADO


@pytest.mark.skipif(os.name != "posix", reason="permisos POSIX")
def test_sin_costo_de_manija_las_bolsas_con_manija_quedan_sin_precio(tmp_path: Path) -> None:
    precios = _precios(tmp_path, manija=None, logo="2")
    con_manija = [c for c in precios if c.manija == "Con manija"]
    assert con_manija and all(precios[c] is None for c in con_manija)
    assert any(p is not None for c, p in precios.items() if c.manija == "Sin manija")


CON_VALOR_CON_TODO_CARGADO = 88  # con datos ficticios completos: todas tienen precio
