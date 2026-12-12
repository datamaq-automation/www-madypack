# SPDX-License-Identifier: AGPL-3.0-or-later
"""Componentes dios: archivos, clases y funciones sobre umbral (adaptado de la plantilla spec).

Umbrales de la plantilla, sin relajar. Lo que hoy los supera es xfail estricto con su motivo;
al corregirlo el xfail falla y hay que quitarlo. Plan: issue de deuda técnica.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2] / "src"
MAX_LINEAS_ARCHIVO = 400
MAX_METODOS_CLASE = 15
MAX_LINEAS_CLASE = 250
MAX_LINEAS_FUNCION = 60
MAX_CICLOMATICA = 10
_DECISIONES = (
    ast.If,
    ast.For,
    ast.While,
    ast.Try,
    ast.With,
    ast.BoolOp,
    ast.IfExp,
    ast.comprehension,
)


def _ciclomatica(nodo: ast.AST) -> int:
    return 1 + sum(1 for n in ast.walk(nodo) if isinstance(n, _DECISIONES))


def _violaciones() -> list[str]:
    hallazgos: list[str] = []
    for archivo in sorted(RAIZ.rglob("*.py")):
        fuente = archivo.read_text(encoding="utf-8")
        ruta = archivo.relative_to(RAIZ.parent)
        if len(fuente.splitlines()) > MAX_LINEAS_ARCHIVO:
            hallazgos.append(f"archivo {ruta}")
        arbol = ast.parse(fuente)
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.ClassDef):
                metodos = [
                    n for n in nodo.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
                ]
                if len(metodos) > MAX_METODOS_CLASE:
                    hallazgos.append(f"clase {ruta}:{nodo.name} ({len(metodos)} métodos)")
                if (
                    nodo.end_lineno
                    and nodo.lineno
                    and nodo.end_lineno - nodo.lineno > MAX_LINEAS_CLASE
                ):
                    hallazgos.append(f"clase {ruta}:{nodo.name} (líneas)")
            if isinstance(nodo, ast.FunctionDef | ast.AsyncFunctionDef):
                largo = (nodo.end_lineno or 0) - nodo.lineno
                if largo > MAX_LINEAS_FUNCION:
                    hallazgos.append(f"función {ruta}:{nodo.name} ({largo} líneas)")
                if _ciclomatica(nodo) > MAX_CICLOMATICA:
                    hallazgos.append(f"función {ruta}:{nodo.name} (complejidad)")
    return hallazgos


# Excepción documentada: services del asistente supera el umbral por la reorganización #586
# (370 líneas hoy, unas 520 al terminar). Plan de partición en el issue #615. Xfail estricto: al
# bajar de 400 líneas el xfail falla y hay que quitarlo.
ARCHIVO_CON_XFAIL = "archivo src/domain/asistente/services.py"
# Excepción documentada: services del costeo supera el umbral al aplanar domain/costeo (440 líneas).
# Plan de partición en el issue #620. Mismo criterio: xfail estricto.
ARCHIVO_COSTEO_CON_XFAIL = "archivo src/domain/costeo/services.py"
# Excepción documentada: services de cotizaciones supera el umbral tras mover exportes y las
# validaciones de cotizacion (650 líneas hoy). Plan de partición en el issue #641.
# Mismo criterio: xfail estricto.
ARCHIVO_COTIZACIONES_CON_XFAIL = "archivo src/domain/cotizaciones/services.py"
# Excepción documentada: value_objects de cotizaciones supera el umbral al mover constantes, la
# excepción de validación y LineaBolsa/Cotizacion (458 líneas). Plan de partición en el issue #641.
ARCHIVO_COTIZACIONES_VO_CON_XFAIL = "archivo src/domain/cotizaciones/value_objects.py"
EXCEPCIONES_DE_TAMANO = {
    ARCHIVO_CON_XFAIL,
    ARCHIVO_COSTEO_CON_XFAIL,
    ARCHIVO_COTIZACIONES_CON_XFAIL,
    ARCHIVO_COTIZACIONES_VO_CON_XFAIL,
}


def test_no_hay_archivos_que_superen_el_umbral_de_lineas() -> None:
    assert not [
        h for h in _violaciones() if h.startswith("archivo") and h not in EXCEPCIONES_DE_TAMANO
    ]


@pytest.mark.xfail(
    strict=True,
    reason="domain/asistente/services.py supera 400 líneas (reorganización #586; plan en #615)",
)
def test_services_del_asistente_respeta_el_umbral_de_lineas() -> None:
    assert ARCHIVO_CON_XFAIL not in _violaciones()


@pytest.mark.xfail(
    strict=True,
    reason="domain/costeo/services.py supera 400 líneas (reorganización #586; plan en #620)",
)
def test_services_del_costeo_respeta_el_umbral_de_lineas() -> None:
    assert ARCHIVO_COSTEO_CON_XFAIL not in _violaciones()


@pytest.mark.xfail(
    strict=True,
    reason="domain/cotizaciones/services.py supera 400 líneas (reorganización #586; plan en #641)",
)
def test_services_de_cotizaciones_respeta_el_umbral_de_lineas() -> None:
    assert ARCHIVO_COTIZACIONES_CON_XFAIL not in _violaciones()


@pytest.mark.xfail(
    strict=True,
    reason=(
        "domain/cotizaciones/value_objects.py supera 400 líneas (reorganización #586; plan en #641)"
    ),
)
def test_value_objects_de_cotizaciones_respeta_el_umbral_de_lineas() -> None:
    assert ARCHIVO_COTIZACIONES_VO_CON_XFAIL not in _violaciones()


def test_no_hay_clases_dios() -> None:
    assert not [h for h in _violaciones() if h.startswith("clase")]


def test_no_hay_funciones_dios() -> None:
    assert not [h for h in _violaciones() if h.startswith("función")]
