# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/arquitectura/test_reglas_lote1.py
"""Reglas de entrada y salida y de cruces entre contextos (épica #586).

- El dominio no usa red, bases de datos ni procesos. `application/` no usa red ni bases de datos:
  van por un puerto.
- Ningún contexto de negocio importa a otro. Los contextos salen de las carpetas: uno nuevo queda
  cubierto solo.
- El núcleo compartido (`compartido` y su adaptador `catalogo`) lo puede importar cualquiera, y él
  no importa a ningún contexto de negocio.
- `infrastructure` fuera de `composicion` y `cli` no cruza más de un contexto en un mismo módulo.

Cada regla recibe la carpeta `src`, así se prueba también con una infracción a propósito.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[3] / "src"
CAPAS_CON_CONTEXTOS = ("domain", "application", "adapters")
NUCLEO_COMPARTIDO = frozenset({"compartido", "catalogo"})

# `urllib` y `http` solos también cuentan: después de `import urllib` se llega a `urllib.request`.
# `urllib.parse` y `http.HTTPStatus` no usan la red y se permiten. `importlib` esquivaría la regla.
RED_Y_BASES = frozenset(
    {
        *("aiohttp", "asyncio", "boto3", "ftplib", "http", "http.client", "http.server", "httpx"),
        *("imaplib", "importlib", "poplib", "pymysql", "requests", "smtplib", "socket"),
        *("socketserver", "sqlite3", "ssl", "urllib", "urllib.request", "urllib3", "websockets"),
        "xmlrpc",
    }
)
PROCESOS = frozenset({"multiprocessing", "os", "pty", "subprocess"})
SOLO_EXACTOS = frozenset({"http", "urllib"})


def _modulos_importados(archivo: Path) -> Iterator[str]:
    """Nombres importados. `from a import b` da `a.b`: así `from urllib import request` y
    `from src.domain import costeo` no se escapan."""
    for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"), filename=str(archivo))):
        if isinstance(nodo, ast.Import):
            yield from (alias.name.removeprefix("src.") for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.level == 0:
            yield from (f"{nodo.module}.{a.name}".removeprefix("src.") for a in nodo.names)


def _archivos(src: Path, capa: str) -> Iterator[Path]:
    yield from (p for p in sorted((src / capa).rglob("*.py")) if "__pycache__" not in p.parts)


def _contextos_de_negocio(src: Path) -> frozenset[str]:
    return frozenset(
        carpeta.name
        for capa in CAPAS_CON_CONTEXTOS
        if (src / capa).is_dir()
        for carpeta in (src / capa).iterdir()
        if carpeta.is_dir() and carpeta.name not in NUCLEO_COMPARTIDO | {"__pycache__"}
    )


def _contexto_de(modulo: str, contextos: frozenset[str]) -> str | None:
    partes = modulo.split(".")
    if len(partes) >= 2 and partes[0] in CAPAS_CON_CONTEXTOS and partes[1] in contextos:
        return partes[1]
    return None


def _esta_prohibido(modulo: str, prohibidos: frozenset[str]) -> bool:
    return any(
        modulo == p or (p not in SOLO_EXACTOS and modulo.startswith(p + ".")) for p in prohibidos
    )


def _usos_prohibidos(src: Path, capa: str, prohibidos: frozenset[str]) -> list[str]:
    return [
        f"{archivo.relative_to(src).as_posix()} importa {modulo}"
        for archivo in _archivos(src, capa)
        for modulo in _modulos_importados(archivo)
        if _esta_prohibido(modulo, prohibidos)
    ]


def _cruces_entre_contextos(src: Path) -> list[str]:
    contextos = _contextos_de_negocio(src)
    return [
        f"{archivo.relative_to(src).as_posix()} -> {modulo}"
        for capa in CAPAS_CON_CONTEXTOS
        for archivo in _archivos(src, capa)
        for modulo in _modulos_importados(archivo)
        if (otro := _contexto_de(modulo, contextos)) is not None
        and otro != archivo.relative_to(src / capa).parts[0]
    ]


def _cruces_en_infrastructure(src: Path) -> list[str]:
    todos = _contextos_de_negocio(src)
    infracciones: list[str] = []
    for archivo in _archivos(src, "infrastructure"):
        relativo = archivo.relative_to(src).as_posix()
        if relativo.startswith(("infrastructure/composicion/", "infrastructure/cli/")):
            continue
        contextos = {c for m in _modulos_importados(archivo) if (c := _contexto_de(m, todos))}
        if len(contextos) > 1:
            infracciones.append(f"{relativo} cruza {sorted(contextos)}")
    return infracciones


def test_el_dominio_no_usa_red_bases_de_datos_ni_procesos() -> None:
    assert _usos_prohibidos(SRC, "domain", RED_Y_BASES | PROCESOS) == []


def test_application_no_usa_red_ni_bases_de_datos() -> None:
    assert _usos_prohibidos(SRC, "application", RED_Y_BASES) == []


def test_ningun_contexto_de_negocio_importa_a_otro() -> None:
    assert _cruces_entre_contextos(SRC) == []


def test_infrastructure_fuera_de_composicion_no_cruza_contextos() -> None:
    assert _cruces_en_infrastructure(SRC) == []


def test_los_contextos_salen_de_las_carpetas() -> None:
    # Si la búsqueda quedara vacía, las reglas de cruces pasarían siempre.
    contextos = _contextos_de_negocio(SRC)
    assert {"asistente", "cotizaciones", "costeo", "precios"} <= contextos
    assert not contextos & NUCLEO_COMPARTIDO


def _escribir(src: Path, ruta: str, contenido: str) -> None:
    destino = src / ruta
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(contenido + "\n", encoding="utf-8")


@pytest.mark.parametrize(
    "linea",
    [
        "import socket",
        "import urllib.request",
        "import urllib",
        "from urllib import request",
        "from urllib.request import urlopen",
        "from http.client import HTTPSConnection",
        "import sqlite3",
        "import requests",
        "import importlib",
    ],
)
@pytest.mark.parametrize("capa", ["domain", "application"])
def test_la_regla_detecta_la_red(tmp_path: Path, capa: str, linea: str) -> None:
    _escribir(tmp_path, f"{capa}/precios/services.py", linea)
    assert len(_usos_prohibidos(tmp_path, capa, RED_Y_BASES)) == 1


@pytest.mark.parametrize("linea", ["import subprocess", "from os import system", "import os.path"])
def test_la_regla_detecta_procesos_en_el_dominio(tmp_path: Path, linea: str) -> None:
    _escribir(tmp_path, "domain/precios/services.py", linea)
    assert len(_usos_prohibidos(tmp_path, "domain", RED_Y_BASES | PROCESOS)) == 1


@pytest.mark.parametrize(
    "linea", ["from urllib.parse import quote", "from http import HTTPStatus", "import json"]
)
def test_la_regla_permite_lo_que_no_usa_la_red(tmp_path: Path, linea: str) -> None:
    _escribir(tmp_path, "application/precios/mappers/m.py", linea)
    assert _usos_prohibidos(tmp_path, "application", RED_Y_BASES) == []


def test_la_regla_detecta_un_contexto_nuevo_sin_declararlo(tmp_path: Path) -> None:
    _escribir(tmp_path, "domain/pagos/entities.py", "from src.domain.compartido import ports")
    _escribir(tmp_path, "application/pagos/use_cases/u.py", "from src.domain.envios import ports")
    _escribir(tmp_path, "adapters/envios/gateways/g.py", "from src.domain import pagos")
    assert _cruces_entre_contextos(tmp_path) == [
        "application/pagos/use_cases/u.py -> domain.envios.ports",
        "adapters/envios/gateways/g.py -> domain.pagos",
    ]


def test_la_regla_detecta_el_nucleo_que_importa_un_contexto(tmp_path: Path) -> None:
    _escribir(tmp_path, "domain/pagos/entities.py", "")
    _escribir(tmp_path, "adapters/catalogo/gateways/g.py", "from src.domain.pagos import entities")
    assert _cruces_entre_contextos(tmp_path) == [
        "adapters/catalogo/gateways/g.py -> domain.pagos.entities"
    ]


def test_la_regla_detecta_un_cruce_en_infrastructure(tmp_path: Path) -> None:
    cruce = "from src.domain.pagos import a\nfrom src.domain.envios import b"
    _escribir(tmp_path, "domain/pagos/entities.py", "")
    _escribir(tmp_path, "domain/envios/entities.py", "")
    _escribir(tmp_path, "infrastructure/fastapi/r.py", cruce)
    _escribir(tmp_path, "infrastructure/composicion/c.py", cruce)
    assert _cruces_en_infrastructure(tmp_path) == [
        "infrastructure/fastapi/r.py cruza ['envios', 'pagos']"
    ]
