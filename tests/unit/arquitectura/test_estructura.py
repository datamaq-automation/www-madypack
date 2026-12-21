# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/arquitectura/test_estructura.py
"""Estructura objetivo (#586): `docs/referencia/estructura-objetivo.md` es la fuente.

Este test verifica la estructura objetivo contra el árbol real:

- Rutas: cada ruta de la sección «Rutas obligatorias» existe, o queda como xfail (strict) hasta que
  una fase la mueve. Cuando la fase la crea, el xfail deja de aplicarse solo.
- Reglas de capa 1 a 3 (domain, application): se verifican con ast sobre los imports.
- Las reglas 4 a 6 siguen en `test_dependencias.py` hasta la fase final.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[3]
SRC = RAIZ / "src"
DOC = RAIZ / "docs" / "referencia" / "estructura-objetivo.md"


def rutas_objetivo() -> list[str]:
    seccion = DOC.read_text(encoding="utf-8").split("## Rutas obligatorias", 1)[1]
    return re.findall(r"^- `([^`]+)`", seccion, flags=re.MULTILINE)


def _marca(ruta: str) -> list[pytest.MarkDecorator]:
    if (RAIZ / ruta).exists():
        return []
    return [pytest.mark.xfail(strict=True, reason=f"todavía no existe: {ruta} (fase pendiente)")]


RUTAS = rutas_objetivo()


def test_el_documento_lista_las_rutas_objetivo() -> None:
    assert len(RUTAS) >= 20
    assert all(ruta.startswith(("src/", "tests/", "public/")) for ruta in RUTAS)


@pytest.mark.parametrize("ruta", [pytest.param(r, marks=_marca(r), id=r) for r in RUTAS])
def test_la_ruta_objetivo_existe(ruta: str) -> None:
    assert (RAIZ / ruta).exists()


def _imports(archivo: Path) -> list[str]:
    arbol = ast.parse(archivo.read_text(encoding="utf-8"), filename=str(archivo))
    modulos: list[str] = []
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            modulos += [alias.name.removeprefix("src.") for alias in nodo.names]
        elif isinstance(nodo, ast.ImportFrom) and nodo.level == 0 and nodo.module:
            modulos.append(nodo.module.removeprefix("src."))
    return modulos


def _archivos(carpeta: Path) -> list[Path]:
    return sorted(p for p in carpeta.rglob("*.py") if "__pycache__" not in p.parts)


def _infracciones_de_dominio(src: Path) -> list[str]:
    """Regla 1: domain/<c> importa solo stdlib, catalogo y domain/<c>."""
    fallas: list[str] = []
    for archivo in _archivos(src / "domain"):
        contexto = archivo.relative_to(src / "domain").parts[0]
        for modulo in _imports(archivo):
            raiz, *resto = modulo.split(".")
            if raiz in sys.stdlib_module_names or raiz == "catalogo":
                continue
            if raiz == "domain" and resto[:1] in ([contexto], ["compartido"]):
                continue
            fallas.append(f"{archivo.relative_to(src)} importa {modulo}")
    return fallas


def _infracciones_de_aplicacion(src: Path) -> list[str]:
    """Regla 2: <c>/application no importa adapters, infrastructure ni frameworks."""
    prohibidos = {"fastapi", "starlette", "sqlite3", "smtplib", "httpx", "requests", "sqlalchemy"}
    fallas: list[str] = []
    for carpeta in sorted(src.rglob("application")):
        if not carpeta.is_dir() or "__pycache__" in carpeta.parts:
            continue
        for archivo in _archivos(carpeta):
            for modulo in _imports(archivo):
                partes = modulo.split(".")
                if partes[0] in prohibidos or {"adapters", "infrastructure"} & set(partes):
                    fallas.append(f"{archivo.relative_to(src)} importa {modulo}")
    return fallas


def _infracciones_de_adaptadores(src: Path) -> list[str]:
    """Regla 3: adapters/<c> no importa infrastructure."""
    fallas: list[str] = []
    for carpeta in sorted(src.rglob("adapters")):
        if not carpeta.is_dir() or "__pycache__" in carpeta.parts:
            continue
        for archivo in _archivos(carpeta):
            for modulo in _imports(archivo):
                if "infrastructure" in modulo.split("."):
                    fallas.append(f"{archivo.relative_to(src)} importa {modulo}")
    return fallas


def test_los_adaptadores_no_importan_infrastructure() -> None:
    assert _infracciones_de_adaptadores(SRC) == []


def test_el_dominio_solo_importa_stdlib_catalogo_y_su_contexto() -> None:
    assert _infracciones_de_dominio(SRC) == []


def test_la_aplicacion_no_importa_adaptadores_ni_frameworks() -> None:
    assert _infracciones_de_aplicacion(SRC) == []


def test_la_regla_detecta_una_infraccion_de_dominio(tmp_path: Path) -> None:
    dominio = tmp_path / "domain" / "precios"
    dominio.mkdir(parents=True)
    codigo = "import fastapi\nfrom domain.costeo import x\n"
    (dominio / "malo.py").write_text(codigo, encoding="utf-8")
    assert len(_infracciones_de_dominio(tmp_path)) == 2


# Nombres de archivo de la plantilla dentro de domain/<contexto>/
# (ver docs/referencia/estructura-objetivo.md).
PLANTILLA_DOMINIO = frozenset(
    {
        "__init__.py",
        "entities.py",
        "value_objects.py",
        "services.py",
        "ports.py",
        "events.py",
        "exceptions.py",
    }
)


def _archivos_de_dominio(contexto: str) -> list[str]:
    carpeta = SRC / "domain" / contexto
    return sorted(
        str(p.relative_to(carpeta)) for p in carpeta.rglob("*.py") if "__pycache__" not in p.parts
    )


def _contextos_de_dominio() -> list[str]:
    return sorted(
        p.name for p in (SRC / "domain").iterdir() if p.is_dir() and p.name != "__pycache__"
    )


def _infracciones_raiz_domain(raiz_domain: Path) -> list[str]:
    errores: list[str] = []
    archivos_sueltos = sorted(
        p.name for p in raiz_domain.iterdir() if p.is_file() and p.name != "__init__.py"
    )
    if archivos_sueltos:
        errores.append(f"archivos sueltos fuera de bounded contexts: {archivos_sueltos}")
    init_raiz = raiz_domain / "__init__.py"
    if not init_raiz.is_file():
        errores.append("falta __init__.py en la raíz de domain")
    elif init_raiz.stat().st_size != 0:
        errores.append(f"domain/__init__.py pesa {init_raiz.stat().st_size} bytes (debe ser 0)")
    return errores


def _infracciones_contexto_domain(carpeta: Path) -> list[str]:
    errores: list[str] = []
    carpetas_permitidas = {f.removesuffix(".py") for f in PLANTILLA_DOMINIO - {"__init__.py"}}
    subdirectorios = sorted(
        p.name for p in carpeta.iterdir() if p.is_dir() and p.name != "__pycache__"
    )
    extra_dirs = [d for d in subdirectorios if d not in carpetas_permitidas]
    if extra_dirs:
        errores.append(f"domain/{carpeta.name} tiene subdirectorios: {extra_dirs}")
    init_ctx = carpeta / "__init__.py"
    if not init_ctx.is_file():
        errores.append(f"falta domain/{carpeta.name}/__init__.py")
    elif init_ctx.stat().st_size != 0:
        errores.append(
            f"domain/{carpeta.name}/__init__.py pesa {init_ctx.stat().st_size} bytes (debe ser 0)"
        )
    no_conformes = sorted(
        str(p.relative_to(carpeta))
        for p in carpeta.rglob("*.py")
        if "__pycache__" not in p.parts
        and not (
            len(p.relative_to(carpeta).parts) == 2
            and p.relative_to(carpeta).parts[0] in carpetas_permitidas
        )
        and p.relative_to(carpeta).as_posix() not in PLANTILLA_DOMINIO
    )
    if no_conformes:
        errores.append(f"domain/{carpeta.name} tiene archivos fuera de plantilla: {no_conformes}")
    archivos_funcionales = [
        p.name for p in carpeta.iterdir() if p.is_file() and p.name != "__init__.py"
    ]
    if not archivos_funcionales:
        errores.append(
            f"domain/{carpeta.name} solo tiene __init__.py (requiere al menos un módulo funcional)"
        )
    return errores


def test_raiz_de_domain_solo_tiene_init_vacio_y_contextos() -> None:
    assert _infracciones_raiz_domain(SRC / "domain") == []


@pytest.mark.parametrize("contexto", _contextos_de_dominio())
def test_los_archivos_de_domain_usan_los_nombres_de_la_plantilla(contexto: str) -> None:
    assert _infracciones_contexto_domain(SRC / "domain" / contexto) == []


def test_la_regla_detecta_desviaciones_en_estructura_de_domain(tmp_path: Path) -> None:
    raiz = tmp_path / "domain"
    raiz.mkdir()
    (raiz / "__init__.py").write_text("# no vacio\n", encoding="utf-8")
    (raiz / "suelto.py").write_text("", encoding="utf-8")
    ctx = raiz / "pedidos"
    ctx.mkdir()
    (ctx / "__init__.py").write_text("x = 1\n", encoding="utf-8")
    (ctx / "extra.py").write_text("", encoding="utf-8")
    (ctx / "sub").mkdir()

    errores = _infracciones_raiz_domain(raiz) + _infracciones_contexto_domain(ctx)
    assert len(errores) == 5

    vacio = raiz / "vacio"
    vacio.mkdir()
    (vacio / "__init__.py").write_text("", encoding="utf-8")
    errores_vacio = _infracciones_contexto_domain(vacio)
    assert len(errores_vacio) == 1


_SUBCARPETAS_APPLICATION = frozenset({"use_cases", "dtos", "mappers", "gateways"})
_SUBCARPETAS_ADAPTERS = frozenset({"controllers", "presenters", "gateways"})


def _archivos_fuera_de_subcarpetas(capa: str, permitidas: frozenset[str]) -> list[str]:
    base = SRC / capa
    fuera: list[str] = []
    for archivo in _archivos(base):
        rel = archivo.relative_to(base).parts
        if len(rel) == 1 and rel[0] == "__init__.py":
            continue
        if len(rel) >= 2 and (rel[1] == "__init__.py" or rel[1] in permitidas):
            continue
        fuera.append(f"{capa}/{'/'.join(rel)}")
    return fuera


def test_los_archivos_de_application_usan_subcarpetas_objetivo() -> None:
    assert _archivos_fuera_de_subcarpetas("application", _SUBCARPETAS_APPLICATION) == []


def test_los_archivos_de_adapters_usan_subcarpetas_objetivo() -> None:
    assert _archivos_fuera_de_subcarpetas("adapters", _SUBCARPETAS_ADAPTERS) == []
