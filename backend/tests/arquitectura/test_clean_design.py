"""Diseño limpio (adaptado de la plantilla spec): herencia y métodos intermediarios.

Umbrales de la plantilla, sin relajar. Lo que no los cumple es xfail estricto, con plan en un issue.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2] / "src"
MAX_PROFUNDIDAD_HERENCIA = 2


def _clases() -> dict[str, list[list[str]]]:
    bases: dict[str, list[list[str]]] = {}
    for archivo in RAIZ.rglob("*.py"):
        for nodo in ast.parse(archivo.read_text(encoding="utf-8")).body:
            if isinstance(nodo, ast.ClassDef):
                nombres = [_nombre(b) for b in nodo.bases]
                bases.setdefault(nodo.name, []).append(nombres)
    return bases


def _nombre(base: ast.expr) -> str:
    if isinstance(base, ast.Name):
        return base.id
    if isinstance(base, ast.Attribute):
        return base.attr
    return "?"


def _profundidad(
    nombre: str, bases: dict[str, list[list[str]]], visitados: tuple[str, ...] = ()
) -> int:
    if nombre in visitados or nombre not in bases:
        return 0
    return max(
        (1 + _profundidad(b, bases, (*visitados, nombre)) for bs in bases[nombre] for b in bs),
        default=0,
    )


def _intermediarios() -> list[str]:
    """Métodos cuyo cuerpo es solo delegar en un atributo (self.x.metodo(...))."""
    hallazgos: list[str] = []
    for archivo in sorted(RAIZ.rglob("*.py")):
        for clase in [
            n
            for n in ast.parse(archivo.read_text(encoding="utf-8")).body
            if isinstance(n, ast.ClassDef)
        ]:
            for metodo in clase.body:
                if not isinstance(metodo, ast.FunctionDef) or metodo.name.startswith("__"):
                    continue
                cuerpo = [
                    s
                    for s in metodo.body
                    if not isinstance(s, ast.Expr) or not isinstance(s.value, ast.Constant)
                ]
                if len(cuerpo) != 1 or not isinstance(cuerpo[0], ast.Return | ast.Expr):
                    continue
                llamada = cuerpo[0].value
                if (
                    isinstance(llamada, ast.Call)
                    and isinstance(llamada.func, ast.Attribute)
                    and isinstance(llamada.func.value, ast.Attribute)
                    and isinstance(llamada.func.value.value, ast.Name)
                    and llamada.func.value.value.id == "self"
                ):
                    hallazgos.append(
                        f"{archivo.relative_to(RAIZ.parent)}:{clase.name}.{metodo.name}"
                    )
    return hallazgos


def test_la_herencia_no_supera_la_profundidad_maxima() -> None:
    bases = _clases()
    profundas = [n for n in bases if _profundidad(n, bases) > MAX_PROFUNDIDAD_HERENCIA]
    assert not profundas


@pytest.mark.xfail(
    strict=True,
    reason="hay métodos intermediarios que solo delegan (9); plan en issue de deuda técnica",
)
def test_no_hay_metodos_intermediarios() -> None:
    assert not _intermediarios()
