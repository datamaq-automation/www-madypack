# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reglas del lote 1 de la épica #586: I/O fuera del dominio, asistente en los cruces y
infrastructure fuera de la composición.

- El dominio de cualquier contexto no importa `sqlite3` ni `smtplib` (I/O de persistencia y correo).
- Ningún contexto de negocio importa a otro, `asistente` incluido; `catalogo` es la excepción.
- `infrastructure` fuera de `composicion` no cruza más de un contexto de negocio en un mismo módulo.
  Hoy `infrastructure/fastapi/asistente.py` lo viola: es una excepción conocida, xfail estricto,
  que se corrige en L1 (renombre de asistente); no hay excepción permanente.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src"
CONTEXTOS_DE_NEGOCIO = frozenset(
    {
        "asistente",
        "cotizaciones",
        "costeo",
        "precios",
        "presupuestos",
        "integracion_xubio",
        "remuneraciones",
    }
)
MODULOS_PROHIBIDOS_EN_DOMINIO = frozenset({"sqlite3", "smtplib"})


def _modulos_importados(archivo: Path) -> Iterator[str]:
    for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"), filename=str(archivo))):
        if isinstance(nodo, ast.Import):
            yield from (alias.name for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.level == 0:
            yield nodo.module


def _archivos(capa: str) -> Iterator[Path]:
    yield from (p for p in (SRC / capa).rglob("*.py") if "__pycache__" not in p.parts)


def _contexto_de(modulo: str) -> str | None:
    partes = modulo.split(".")
    capa_ok = len(partes) >= 2 and partes[0] in {"domain", "application", "adapters"}
    if capa_ok and partes[1] in CONTEXTOS_DE_NEGOCIO:
        return partes[1]
    return None


def test_el_dominio_no_importa_sqlite3_ni_smtplib() -> None:
    infracciones = [
        f"{archivo.relative_to(SRC)} importa {modulo}"
        for archivo in _archivos("domain")
        for modulo in _modulos_importados(archivo)
        if modulo.split(".")[0] in MODULOS_PROHIBIDOS_EN_DOMINIO
    ]
    assert infracciones == [], "I/O en el dominio:\n" + "\n".join(infracciones)


def test_ningun_contexto_de_negocio_importa_a_otro_incluido_asistente() -> None:
    infracciones: list[str] = []
    for capa in ("domain", "application", "adapters"):
        for archivo in _archivos(capa):
            propio = _contexto_de(f"{capa}.{archivo.relative_to(SRC / capa).parts[0]}")
            if propio is None:
                continue
            for modulo in _modulos_importados(archivo):
                otro = _contexto_de(modulo)
                if otro is not None and otro != propio:
                    infracciones.append(f"{archivo.relative_to(SRC)} -> {modulo}")
    assert infracciones == [], "cruces entre contextos de negocio:\n" + "\n".join(infracciones)


@pytest.mark.xfail(
    strict=True,
    reason=(
        "excepción conocida: infrastructure/fastapi/asistente.py cruza asistente y cotizaciones; "
        "se corrige en L1 (renombre de asistente), sin excepción permanente"
    ),
)
def test_infrastructure_fuera_de_composicion_no_cruza_contextos() -> None:
    infracciones: list[str] = []
    for archivo in _archivos("infrastructure"):
        relativo = archivo.relative_to(SRC).as_posix()
        if relativo.startswith("infrastructure/composicion/"):
            continue
        contextos = {c for m in _modulos_importados(archivo) if (c := _contexto_de(m))}
        if len(contextos) > 1:
            infracciones.append(f"{relativo} cruza {sorted(contextos)}")
    assert infracciones == [], "infrastructure fuera de composición cruza contextos:\n" + "\n".join(
        infracciones
    )
