# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/arquitectura/test_margenes_no_se_mezclan.py
"""Los dos márgenes son distintos: contribución (costo variable) y ganancia (costo completo).

Falla si aparece un tipo «margen» genérico o si un cálculo mezcla los dos.
"""

from __future__ import annotations

import ast
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3] / "src"
INDICADORES = RAIZ / "domain" / "precios" / "entities.py"


def _clases() -> dict[str, ast.ClassDef]:
    arbol = ast.parse(INDICADORES.read_text(encoding="utf-8"))
    return {n.name: n for n in arbol.body if isinstance(n, ast.ClassDef)}


def _nombres_usados(clase: ast.ClassDef) -> set[str]:
    return {n.id for n in ast.walk(clase) if isinstance(n, ast.Name)} | {
        n.attr for n in ast.walk(clase) if isinstance(n, ast.Attribute)
    }


def test_existen_los_dos_conceptos_con_su_nombre() -> None:
    clases = _clases()
    assert "MargenDeContribucion" in clases
    assert "MargenDeGanancia" in clases


def test_no_hay_un_tipo_margen_generico_en_ningun_modulo() -> None:
    genericos = []
    for archivo in RAIZ.rglob("*.py"):
        arbol = ast.parse(archivo.read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.ClassDef) and nodo.name in {"Margen", "MargenGenerico"}:
                genericos.append(f"{archivo.name}:{nodo.name}")
    assert not genericos


def test_la_contribucion_no_usa_el_costo_completo_y_la_ganancia_no_usa_el_variable() -> None:
    clases = _clases()
    usados_contribucion = _nombres_usados(clases["MargenDeContribucion"])
    usados_ganancia = _nombres_usados(clases["MargenDeGanancia"])
    assert "costo_completo" not in usados_contribucion
    assert "costo_variable" not in usados_ganancia
