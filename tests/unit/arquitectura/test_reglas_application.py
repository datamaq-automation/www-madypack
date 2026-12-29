# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/arquitectura/test_reglas_application.py
"""Reglas de `application/`: los puertos viven en el dominio, y la fecha, la espera y los
cronómetros entran por un puerto.

La espera y los cronómetros tienen desvíos conocidos (`DESVIOS_DE_TIEMPO`): la lista solo puede
achicarse. Ver docs/referencia/arquitectura-ddd.md, sección 6.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[3] / "src"
BASES_DE_PUERTO = frozenset({"typing.Protocol", "abc.ABC", "abc.ABCMeta"})
LECTURAS_DE_FECHA = frozenset(
    {
        *("datetime.datetime.now", "datetime.datetime.utcnow", "datetime.datetime.today"),
        *("datetime.date.today", "time.time", "time.time_ns", "time.localtime", "time.gmtime"),
        "time.ctime",
    }
)
ESPERA_Y_CRONOMETROS = frozenset(
    {
        *("time.sleep", "time.perf_counter", "time.perf_counter_ns", "time.monotonic"),
        *("time.monotonic_ns", "time.process_time", "time.process_time_ns"),
    }
)
# Archivo y función del sistema que hoy usa. Al corregir uno, la prueba pide sacarlo de acá.
DESVIOS_DE_TIEMPO = frozenset(
    {
        ("application/cotizaciones/use_cases/envio_mails.py", "time.sleep"),
        ("application/cotizaciones/use_cases/envio_mails.py", "time.perf_counter"),
        ("application/cotizaciones/use_cases/registrar_cotizacion.py", "time.perf_counter"),
    }
)


def _alias(arbol: ast.AST) -> dict[str, str]:
    """Nombre usado en el archivo -> nombre completo: `import datetime as dt` da dt -> datetime."""
    nombres: dict[str, str] = {}
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            for a in nodo.names:
                nombres[a.asname or a.name.split(".")[0]] = (
                    a.name if a.asname else a.name.split(".")[0]
                )
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            for a in nodo.names:
                nombres[a.asname or a.name] = f"{nodo.module}.{a.name}"
    return nombres


def _completo(expresion: ast.expr, alias: dict[str, str]) -> str:
    if isinstance(expresion, ast.Subscript):  # Protocol[T]
        return _completo(expresion.value, alias)
    if isinstance(expresion, ast.Attribute):
        return f"{_completo(expresion.value, alias)}.{expresion.attr}"
    if isinstance(expresion, ast.Name):
        return alias.get(expresion.id, expresion.id)
    return "?"


def _arboles(src: Path) -> Iterator[tuple[str, ast.Module]]:
    for archivo in sorted((src / "application").rglob("*.py")):
        if "__pycache__" not in archivo.parts:
            yield (
                archivo.relative_to(src).as_posix(),
                ast.parse(archivo.read_text(encoding="utf-8")),
            )


def _puertos(src: Path) -> list[str]:
    hallazgos: list[str] = []
    for ruta, arbol in _arboles(src):
        alias = _alias(arbol)
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.ClassDef):
                bases = [*nodo.bases, *(k.value for k in nodo.keywords)]
                if any(_completo(b, alias) in BASES_DE_PUERTO for b in bases):
                    hallazgos.append(f"{ruta}:{nodo.lineno} define el puerto {nodo.name}")
    return hallazgos


def _usos(src: Path, prohibidos: frozenset[str]) -> list[tuple[str, str]]:
    """(archivo, nombre) por cada uso. También cuenta pasar la función sin llamarla:
    `default_factory=datetime.now`."""
    return [
        (ruta, nombre)
        for ruta, arbol in _arboles(src)
        for alias in [_alias(arbol)]
        for nodo in ast.walk(arbol)
        if isinstance(nodo, ast.Attribute | ast.Name)
        and (nombre := _completo(nodo, alias)) in prohibidos
    ]


def test_application_no_define_puertos() -> None:
    assert _puertos(SRC) == []


def test_application_no_lee_la_fecha_del_sistema() -> None:
    assert _usos(SRC, LECTURAS_DE_FECHA) == []


def test_application_no_espera_ni_mide_el_tiempo_por_su_cuenta() -> None:
    usos = set(_usos(SRC, ESPERA_Y_CRONOMETROS))
    assert usos - DESVIOS_DE_TIEMPO == set(), "desvío nuevo: pasalo por un puerto"
    assert DESVIOS_DE_TIEMPO - usos == set(), "ya no ocurre: sacalo de DESVIOS_DE_TIEMPO"


def test_la_busqueda_encuentra_archivos() -> None:
    # Si la carpeta cambiara de nombre, las dos reglas pasarían siempre.
    assert any("/use_cases/" in ruta for ruta, _ in _arboles(SRC))


def _escribir(src: Path, codigo: str) -> None:
    carpeta = src / "application" / "pagos" / "use_cases"
    carpeta.mkdir(parents=True)
    (carpeta / "u.py").write_text(codigo + "\n", encoding="utf-8")


@pytest.mark.parametrize(
    "codigo",
    [
        "from typing import Protocol\nclass Fuente(Protocol): ...",
        "import typing as t\nclass Fuente(t.Protocol[int]): ...",
        "from abc import ABC\nclass Fuente(ABC): ...",
        "import abc\nclass Fuente(metaclass=abc.ABCMeta): ...",
    ],
)
def test_la_regla_detecta_un_puerto(tmp_path: Path, codigo: str) -> None:
    _escribir(tmp_path, codigo)
    assert len(_puertos(tmp_path)) == 1


@pytest.mark.parametrize(
    "codigo",
    [
        "from datetime import datetime, UTC\nx = datetime.now(UTC)",
        "import datetime as dt\nx = dt.datetime.utcnow()",
        "from datetime import date as d\nx = d.today()",
        "import time\nx = time.time()",
        "from time import time\nx = time()",
        "from datetime import datetime\nfabrica = dict(default_factory=datetime.now)",
    ],
)
def test_la_regla_detecta_la_fecha_del_sistema(tmp_path: Path, codigo: str) -> None:
    _escribir(tmp_path, codigo)
    assert len(_usos(tmp_path, LECTURAS_DE_FECHA)) == 1


@pytest.mark.parametrize(
    "codigo",
    [
        "import time\ntime.sleep(1)",
        "from time import sleep as dormir\ndormir(1)",
        "import time as t\nx = t.perf_counter()",
        "from time import monotonic\nreloj = monotonic",
    ],
)
def test_la_regla_detecta_la_espera_y_los_cronometros(tmp_path: Path, codigo: str) -> None:
    _escribir(tmp_path, codigo)
    assert len(_usos(tmp_path, ESPERA_Y_CRONOMETROS)) == 1


@pytest.mark.parametrize(
    "codigo",
    [
        "from datetime import datetime\nx = datetime.fromisoformat('2026-01-01')",
        "class Caso:\n    def execute(self):\n        return self._reloj.ahora()",
        "import time\nx = time.perf_counter()",
    ],
)
def test_la_regla_permite_lo_que_no_lee_la_fecha(tmp_path: Path, codigo: str) -> None:
    _escribir(tmp_path, codigo)
    assert _usos(tmp_path, LECTURAS_DE_FECHA) == []
