# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/test_architecture.py
"""Validador de la plantilla de 4 círculos (docs/arquitectura/plan-reestructuracion-4-circulos.md).

Cada regla devuelve sus desvíos actuales. La lista declarada de cada regla (DESVIOS) solo puede
achicarse: un desvío nuevo falla, y un desvío ya corregido que sigue en la lista también falla.
Las excepciones declaradas (EXCEPCIONES) no se validan en ninguna regla.
"""
# La línea base lista rutas largas, una por línea.
# ruff: noqa: E501

from __future__ import annotations

import ast
import importlib.util
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]


SRC = RAIZ / "src"


TESTS = RAIZ / "tests"


EXCEPCIONES: tuple[str, ...] = ()


CARPETAS_DOMINIO = frozenset(
    {"entities", "value_objects", "services", "ports", "events", "exceptions"}
)


PLANTILLA_DOMINIO = frozenset(
    {
        "entities.py",
        "value_objects.py",
        "services.py",
        "events.py",
        "exceptions.py",
        "ports.py",
    }
)


SUBCARPETAS_APPLICATION = frozenset({"use_cases", "dtos", "mappers"})


SUBCARPETAS_ADAPTERS = frozenset({"controllers", "presenters", "gateways"})


RAICES_SRC = frozenset({"domain", "application", "adapters", "infrastructure"})


ARCHIVOS_RAIZ_SRC = frozenset({"main.py", "__init__.py"})


CARPETAS_TESTS = frozenset({"unit", "integration", "e2e", "docs", "scripts", "frontend", "deploy"})


ARCHIVOS_RAIZ_TESTS = frozenset(
    {"__init__.py", "conftest.py", "excepciones.py", "test_architecture.py"}
)


FRAMEWORKS = frozenset({"fastapi", "starlette", "sqlite3", "httpx", "pymysql"})


CAPAS_PROHIBIDAS = {
    "domain": frozenset({"application", "adapters", "infrastructure", "main"}),
    "application": frozenset({"adapters", "infrastructure", "main"}) | FRAMEWORKS,
    "adapters": frozenset({"infrastructure", "main"}),
}


def _rel(ruta: Path) -> str:
    return ruta.relative_to(RAIZ).as_posix()


def _excepto(ruta: Path) -> bool:
    rel = _rel(ruta)
    return any(rel.startswith(e) if e.endswith("/") else rel == e for e in EXCEPCIONES)


def _py(base: Path) -> list[Path]:
    return sorted(p for p in base.rglob("*.py") if "__pycache__" not in p.parts)


def _src() -> list[Path]:
    return [p for p in _py(SRC) if not _excepto(p)]


def _partes(ruta: Path) -> tuple[str, ...]:
    return ruta.relative_to(SRC).parts


def _es_excepcion(clase: ast.ClassDef) -> bool:
    """Una excepción no es un gateway ni un caso de uso: se excluye de las reglas de sufijo."""
    if clase.name.endswith(("Error", "Exception", "Invalida", "Invalido")):
        return True
    for base in clase.bases:
        nombre = base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", "")
        if nombre.endswith(("Error", "Exception")):
            return True
    return False


def _clases_publicas(ruta: Path) -> list[ast.ClassDef]:
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    return [
        n
        for n in arbol.body
        if isinstance(n, ast.ClassDef) and not n.name.startswith("_") and not _es_excepcion(n)
    ]


def _modulos_importados(ruta: Path) -> set[str]:
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    mods: set[str] = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            mods.update(a.name.removeprefix("src.") for a in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.level == 0:
            mods.add(nodo.module.removeprefix("src."))
    return mods


def v_init_vacio() -> list[str]:
    """Todo __init__.py de src y tests es de 0 bytes."""
    return [
        _rel(p)
        for base in (SRC, TESTS)
        for p in _py(base)
        if p.name == "__init__.py" and not _excepto(p) and p.stat().st_size > 0
    ]


def v_raiz_src() -> list[str]:
    """La raíz de src solo tiene las cuatro capas y main.py."""
    desvios = []
    for entrada in SRC.iterdir():
        if entrada.name == "__pycache__":
            continue
        if entrada.is_dir() and entrada.name not in RAICES_SRC:
            desvios.append(_rel(entrada) + "/")
        if entrada.is_file() and entrada.name not in ARCHIVOS_RAIZ_SRC:
            desvios.append(_rel(entrada))
    return sorted(desvios)


def v_estructura_domain() -> list[str]:
    """domain/<contexto>/ tiene los archivos de la plantilla. Un archivo que crece a más de 400
    líneas pasa a carpeta del mismo nombre (services.py -> services/), con archivos por tema
    adentro y sin subcarpetas."""
    desvios = []
    for p in _src():
        partes = _partes(p)
        if partes[0] != "domain":
            continue
        if (
            (len(partes) == 2 and p.name != "__init__.py")
            or (len(partes) == 3 and p.name not in PLANTILLA_DOMINIO | {"__init__.py"})
            or (len(partes) == 4 and partes[2] not in CARPETAS_DOMINIO)
            or len(partes) > 4
        ):
            desvios.append(_rel(p))
    return desvios


def v_estructura_application() -> list[str]:
    """application/<contexto>/ solo tiene use_cases, dtos y mappers (los puertos van a domain)."""
    desvios = []
    for p in _src():
        partes = _partes(p)
        if partes[0] != "application" or (len(partes) < 3 and p.name == "__init__.py"):
            continue
        if (len(partes) == 2 and p.name != "__init__.py") or (
            len(partes) >= 3 and partes[2] not in SUBCARPETAS_APPLICATION | {"__init__.py"}
        ):
            desvios.append(_rel(p))
    return desvios


def v_estructura_adapters() -> list[str]:
    """adapters/<contexto>/ solo tiene controllers, presenters y gateways."""
    desvios = []
    for p in _src():
        partes = _partes(p)
        if partes[0] != "adapters":
            continue
        if (len(partes) == 2 and p.name != "__init__.py") or (
            len(partes) >= 3 and partes[2] not in SUBCARPETAS_ADAPTERS | {"__init__.py"}
        ):
            desvios.append(_rel(p))
        elif (
            len(partes) >= 4
            and partes[2] == "gateways"
            and (p.name.startswith("repositorio_") or p.name == "migraciones.py")
        ):
            desvios.append(_rel(p) + " (persistencia en gateways)")
    return desvios


def v_estructura_infrastructure() -> list[str]:
    """infrastructure: fastapi/{routers,dependencies}, {sqlite,mysql}/{models,repositories}."""
    permitidos_por_carpeta = {
        "fastapi": frozenset(
            {"app.py", "routers", "dependencies.py", "dependencies", "__init__.py"}
        ),
        "sqlite": frozenset({"models", "repositories", "__init__.py"}),
        "mysql": frozenset({"models", "repositories", "__init__.py"}),
        "settings": None,
        "plantillas": None,
        "cli": None,
        "composicion": None,
    }
    desvios = []
    for p in _src():
        partes = _partes(p)
        if partes[0] != "infrastructure":
            continue
        if len(partes) == 2 and p.name != "__init__.py":
            desvios.append(_rel(p))
            continue
        if len(partes) < 3 or partes[1] not in permitidos_por_carpeta:
            if len(partes) >= 3:
                desvios.append(_rel(p))
            continue
        permitidos = permitidos_por_carpeta[partes[1]]
        if permitidos is not None and partes[2] not in permitidos:
            desvios.append(_rel(p))
        elif partes[2] == "dependencies" and len(partes) > 4:
            # dependencies/ tiene un archivo por contexto, sin subcarpetas.
            desvios.append(_rel(p))
    return desvios


def v_frameworks() -> list[str]:
    """fastapi, starlette, sqlite3 y httpx solo en infrastructure y en adapters/<ctx>/gateways."""
    desvios = []
    for p in _src():
        partes = _partes(p)
        permitido = partes[0] == "infrastructure" or (
            partes[0] == "adapters" and len(partes) >= 3 and partes[2] == "gateways"
        )
        if permitido:
            continue
        for mod in sorted(_modulos_importados(p)):
            if mod.split(".")[0] in FRAMEWORKS:
                desvios.append(f"{_rel(p)}:{mod}")
    return desvios


def v_direccion_dependencias() -> list[str]:
    """Cada capa solo importa de las de adentro: domain no importa a nadie fuera de la stdlib,
    domain y catalogo; application no importa adapters ni infrastructure; adapters no importa
    infrastructure. Dentro de domain, un contexto no importa a otro (salvo catalogo)."""
    desvios = []
    for p in _src():
        partes = _partes(p)
        capa = partes[0]
        for mod in sorted(_modulos_importados(p)):
            raiz = mod.split(".")[0]
            if capa == "domain":
                contexto = partes[1] if len(partes) > 2 else None
                mal = raiz not in ("domain",) and raiz not in sys.stdlib_module_names
                cruza = (
                    raiz == "domain"
                    and contexto is not None
                    and len(mod.split(".")) > 1
                    and mod.split(".")[1] not in (contexto, "compartido")
                )
                if mal or cruza:
                    desvios.append(f"{_rel(p)}:{mod}")
            elif capa in CAPAS_PROHIBIDAS and raiz in CAPAS_PROHIBIDAS[capa]:
                desvios.append(f"{_rel(p)}:{mod}")
    return desvios


def _sufijo(carpeta: str, sufijos: tuple[str, ...], capa: str = "") -> list[str]:
    desvios = []
    for p in _src():
        partes = _partes(p)
        if partes[0] != capa or carpeta not in partes:
            continue
        for clase in _clases_publicas(p):
            if not clase.name.endswith(sufijos):
                desvios.append(f"{_rel(p)}:{clase.name}")
    return desvios


def v_sufijo_usecase() -> list[str]:
    """Las clases de use_cases terminan en UseCase."""
    return [d for d in _sufijo("use_cases", ("UseCase",), "application")]


def v_execute_usecase() -> list[str]:
    """Todo caso de uso es una clase con método execute (y no una función suelta)."""
    desvios = []
    for p in _src():
        partes = _partes(p)
        if partes[0] != "application" or "use_cases" not in partes:
            continue
        arbol = ast.parse(p.read_text(encoding="utf-8"))
        for nodo in arbol.body:
            if isinstance(nodo, ast.FunctionDef) and not nodo.name.startswith("_"):
                desvios.append(f"{_rel(p)}:{nodo.name}() (función, no clase)")
            if isinstance(nodo, ast.ClassDef) and not nodo.name.startswith("_"):
                metodos = {m.name for m in nodo.body if isinstance(m, ast.FunctionDef)}
                if "execute" not in metodos:
                    desvios.append(f"{_rel(p)}:{nodo.name} sin execute")
    return desvios


def v_sufijo_dto() -> list[str]:
    """Los DTO de dtos/ terminan en Request o Response."""
    desvios = []
    for p in _src():
        partes = _partes(p)
        if partes[0] != "application" or "dtos" not in partes:
            continue
        for clase in _clases_publicas(p):
            if not clase.name.endswith(("Request", "Response")):
                desvios.append(f"{_rel(p)}:{clase.name}")
    return desvios


def v_sufijo_mapper() -> list[str]:
    """Las clases de mappers/ terminan en Mapper."""
    return _sufijo("mappers", ("Mapper",), "application")


def v_sufijo_controller() -> list[str]:
    """Las clases de adapters/<ctx>/controllers terminan en Controller."""
    return _sufijo("controllers", ("Controller",), "adapters")


def v_sufijo_presenter() -> list[str]:
    """Las clases de adapters/<ctx>/presenters terminan en Presenter."""
    return _sufijo("presenters", ("Presenter",), "adapters")


def v_sufijo_gateway() -> list[str]:
    """Las clases de adapters/<ctx>/gateways terminan en Gateway."""
    return _sufijo("gateways", ("Gateway",), "adapters")


def v_sufijo_repository() -> list[str]:
    """Las interfaces de domain/<ctx>/repositories.py terminan en Repository o Gateway."""
    desvios = []
    for p in _src():
        partes = _partes(p)
        if partes[0] != "domain" or p.name != "repositories.py":
            continue
        for clase in _clases_publicas(p):
            if not clase.name.endswith(("Repository", "Gateway")):
                desvios.append(f"{_rel(p)}:{clase.name}")
    return desvios


def v_estructura_tests() -> list[str]:
    """tests/ solo tiene unit, integration, e2e y las carpetas extra declaradas, más los archivos base."""
    desvios = []
    for entrada in TESTS.iterdir():
        if entrada.name == "__pycache__":
            continue
        if entrada.is_dir() and entrada.name not in CARPETAS_TESTS:
            desvios.append(_rel(entrada) + "/")
        if entrada.is_file() and entrada.name not in ARCHIVOS_RAIZ_TESTS:
            desvios.append(_rel(entrada))
    return desvios


REGLAS: dict[str, Callable[[], list[str]]] = {
    "raiz_src": v_raiz_src,
    "estructura_domain": v_estructura_domain,
    "estructura_application": v_estructura_application,
    "estructura_adapters": v_estructura_adapters,
    "estructura_infrastructure": v_estructura_infrastructure,
    "init_vacio": v_init_vacio,
    "frameworks": v_frameworks,
    "direccion_dependencias": v_direccion_dependencias,
    "estructura_tests": v_estructura_tests,
    "sufijo_usecase": v_sufijo_usecase,
    "execute_usecase": v_execute_usecase,
    "sufijo_dto": v_sufijo_dto,
    "sufijo_mapper": v_sufijo_mapper,
    "sufijo_controller": v_sufijo_controller,
    "sufijo_presenter": v_sufijo_presenter,
    "sufijo_gateway": v_sufijo_gateway,
    "sufijo_repository": v_sufijo_repository,
}

# Línea base: desvíos actuales por regla (Fase 0, sin cambios de código). Cada PR de la
# reestructuración debe dejar la lista estrictamente más corta; el test falla si no.
DESVIOS: dict[str, frozenset[str]] = {
    "raiz_src": frozenset(),
    "estructura_domain": frozenset(),
    "estructura_application": frozenset(),
    "estructura_adapters": frozenset(),
    # Puentes temporales para las tareas ya instaladas en el servidor (motivo y retiro: su docstring).
    "estructura_infrastructure": frozenset(
        {
            "src/infrastructure/operacion/__init__.py",
            "src/infrastructure/operacion/estado_respaldo.py",
            "src/infrastructure/operacion/exportar_cotizaciones.py",
            "src/infrastructure/operacion/reenviar_pendientes.py",
            "src/infrastructure/operacion/respaldar_base.py",
            "src/infrastructure/operacion/retencion.py",
        }
    ),
    "init_vacio": frozenset(),
    "frameworks": frozenset(),
    "direccion_dependencias": frozenset(),
    "estructura_tests": frozenset(),
    "sufijo_usecase": frozenset(),
    "execute_usecase": frozenset(),
    "sufijo_dto": frozenset(),
    "sufijo_mapper": frozenset(),
    "sufijo_controller": frozenset(),
    "sufijo_presenter": frozenset(),
    "sufijo_gateway": frozenset(),
    "sufijo_repository": frozenset(),
}


def diferencias(actuales: set[str], esperados: frozenset[str]) -> tuple[list[str], list[str]]:
    """Desvíos nuevos (no están en la lista) y resueltos (siguen en la lista sin existir)."""
    return sorted(actuales - esperados), sorted(esperados - actuales)


@pytest.mark.parametrize("regla", sorted(REGLAS))
def test_desvios_coinciden_con_la_linea_base(regla: str) -> None:
    nuevos, resueltos = diferencias(set(REGLAS[regla]()), DESVIOS[regla])
    assert not nuevos, (
        f"{regla}: desvíos nuevos (corregirlos, no sumarlos a la lista):\n" + "\n".join(nuevos)
    )
    assert not resueltos, (
        f"{regla}: desvíos ya corregidos que siguen en la lista (quitarlos):\n"
        + "\n".join(resueltos)
    )


def test_la_linea_base_detecta_un_desvio_nuevo_y_uno_ya_corregido() -> None:
    lista = frozenset({"src/a.py:X", "src/b.py:Y"})
    nuevos, resueltos = diferencias({"src/a.py:X", "src/c.py:Z"}, lista)
    assert nuevos == ["src/c.py:Z"]  # apareció un desvío que no estaba declarado
    assert resueltos == ["src/b.py:Y"]  # se corrigió y sigue declarado: hay que quitarlo


@pytest.fixture
def arbol(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Un árbol sintético con las mismas reglas: el validador se prueba sin tocar el código real."""
    raiz = tmp_path
    monkeypatch.setitem(globals(), "RAIZ", raiz)
    monkeypatch.setitem(globals(), "SRC", raiz / "src")
    monkeypatch.setitem(globals(), "TESTS", raiz / "tests")
    monkeypatch.setitem(globals(), "EXCEPCIONES", ())
    (raiz / "src").mkdir()
    (raiz / "tests").mkdir()
    return raiz


def _escribir(raiz: Path, ruta: str, contenido: str = "") -> None:
    destino = raiz / ruta
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(contenido, encoding="utf-8")


def test_detecta_frameworks_fuera_de_infra_y_gateways(arbol: Path) -> None:
    _escribir(arbol, "src/adapters/x/controllers/c.py", "from fastapi import APIRouter\n")
    _escribir(arbol, "src/adapters/x/gateways/g.py", "import httpx\n")
    _escribir(arbol, "src/infrastructure/fastapi/r.py", "import fastapi\n")
    assert v_frameworks() == ["src/adapters/x/controllers/c.py:fastapi"]


def test_detecta_dependencia_hacia_afuera_y_entre_contextos(arbol: Path) -> None:
    _escribir(arbol, "src/domain/cotizaciones/services.py", "from application.x import y\n")
    _escribir(arbol, "src/domain/cotizaciones/entities.py", "from domain.costeo import z\n")
    _escribir(arbol, "src/domain/compartido/vo.py", "from domain.cotizaciones import w\n")
    _escribir(arbol, "src/application/a/use_cases/u.py", "from adapters.x import q\n")
    assert v_direccion_dependencias() == [
        "src/application/a/use_cases/u.py:adapters.x",
        "src/domain/compartido/vo.py:domain.cotizaciones",
        "src/domain/cotizaciones/entities.py:domain.costeo",
        "src/domain/cotizaciones/services.py:application.x",
    ]


def test_detecta_init_con_contenido_y_sufijos_mal_nombrados(arbol: Path) -> None:
    _escribir(arbol, "src/adapters/x/__init__.py", "# cabecera\n")
    _escribir(arbol, "src/adapters/x/controllers/c.py", "class Ruta:\n    pass\n")
    _escribir(
        arbol, "src/application/x/use_cases/u.py", "class Hace:\n    def execute(self): ...\n"
    )
    assert v_init_vacio() == ["src/adapters/x/__init__.py"]
    assert v_sufijo_controller() == ["src/adapters/x/controllers/c.py:Ruta"]
    assert v_sufijo_usecase() == ["src/application/x/use_cases/u.py:Hace"]
    assert v_execute_usecase() == []


def test_las_excepciones_no_cuentan_como_gateways(arbol: Path) -> None:
    _escribir(
        arbol,
        "src/adapters/x/gateways/g.py",
        "class ErrorDeGateway(Exception):\n    pass\n\nclass FuenteXGateway:\n    pass\n",
    )
    assert v_sufijo_gateway() == []


def test_no_raw_sql_formatting() -> None:
    hallazgos = []
    for p in _src():
        arbol = ast.parse(p.read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            if (
                isinstance(nodo, ast.Call)
                and isinstance(nodo.func, ast.Name)
                and nodo.func.id == "text"
                and nodo.args
                and isinstance(nodo.args[0], (ast.JoinedStr, ast.BinOp))
            ):
                hallazgos.append(f"{_rel(p)}:{nodo.lineno}")
    assert not hallazgos, f"SQL dinámico prohibido: {hallazgos}"


def test_no_relative_imports() -> None:
    hallazgos = []
    for p in _src():
        arbol = ast.parse(p.read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.ImportFrom) and nodo.level > 0:
                hallazgos.append(f"{_rel(p)}:{nodo.lineno}")
    assert not hallazgos, f"imports relativos prohibidos: {hallazgos}"


def test_jinja2_solo_en_plantillas() -> None:
    for p in _src():
        rel = _rel(p)
        texto = p.read_text(encoding="utf-8")
        if not rel.startswith("src/infrastructure/plantillas/"):
            assert "jinja2" not in _modulos_importados(p), rel
        assert "Jinja2Templates" not in texto and "TemplateResponse" not in texto, rel
        assert "<!doctype" not in texto.lower() and "<html" not in texto.lower(), rel


def test_no_unstructured_prints() -> None:
    hallazgos = []
    for p in _src():
        rel = _rel(p)
        if rel.startswith("src/infrastructure/cli/"):
            continue
        arbol = ast.parse(p.read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            if (
                isinstance(nodo, ast.Call)
                and isinstance(nodo.func, ast.Name)
                and nodo.func.id == "print"
            ):
                hallazgos.append(f"{rel}:{nodo.lineno}")
    assert not hallazgos, f"print() en producción: {hallazgos}"


def test_no_os_environ_direct_access() -> None:
    hallazgos = []
    for p in _src():
        rel = _rel(p)
        if rel == "src/infrastructure/settings/config.py":
            continue
        texto = p.read_text(encoding="utf-8")
        if "os.environ" in texto or "os.getenv" in texto:
            hallazgos.append(rel)
    assert not hallazgos, f"acceso directo a os.environ/os.getenv: {hallazgos}"


def test_relative_path_headers() -> None:
    faltantes = []
    for base in (SRC, TESTS):
        for p in _py(base):
            if p.name == "__init__.py":
                continue
            rel = _rel(p)
            cabecera = "\n".join(p.read_text(encoding="utf-8").splitlines()[:5])
            if rel not in cabecera:
                faltantes.append(rel)
    assert not faltantes, f"archivos sin cabecera de ruta relativa: {faltantes}"


_ARBOL_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p)
    for p in (
        r"^src/__init__\.py$",
        r"^src/main\.py$",
        r"^src/domain/__init__\.py$",
        r"^src/domain/[^/]+/__init__\.py$",
        r"^src/domain/[^/]+/(entities|value_objects|services|ports|events|exceptions)\.py$",
        r"^src/domain/[^/]+/(entities|value_objects|services|ports|events|exceptions)/(__init__|[^/]+)\.py$",
        r"^src/application/__init__\.py$",
        r"^src/application/[^/]+/__init__\.py$",
        r"^src/application/[^/]+/(dtos|mappers)\.py$",
        r"^src/application/[^/]+/(dtos|mappers)/(__init__|[^/]+)\.py$",
        r"^src/application/[^/]+/use_cases/(.+/)?[^/]+\.py$",
        r"^src/adapters/__init__\.py$",
        r"^src/adapters/[^/]+/__init__\.py$",
        r"^src/adapters/[^/]+/(controllers|presenters|gateways)/(.+/)?[^/]+\.py$",
        r"^src/adapters/[^/]+/migraciones_sql/.+\.sql$",
        r"^src/infrastructure/__init__\.py$",
        r"^src/infrastructure/fastapi/__init__\.py$",
        r"^src/infrastructure/fastapi/app\.py$",
        r"^src/infrastructure/fastapi/dependencies\.py$",
        r"^src/infrastructure/fastapi/dependencies/(__init__|[^/]+)\.py$",
        r"^src/infrastructure/fastapi/routers/(.+/)?[^/]+\.py$",
        r"^src/infrastructure/composicion/(__init__|[^/]+)\.py$",
        r"^src/infrastructure/cli/(__init__|[^/]+)\.py$",
        r"^src/infrastructure/plantillas/(__init__|[^/]+)\.py$",
        r"^src/infrastructure/settings/(__init__|config|logger)\.py$",
        r"^src/infrastructure/[^/]+/__init__\.py$",
        r"^src/infrastructure/[^/]+/(models|repositories)/(.+/)?[^/]+\.py$",
        r"^tests/__init__\.py$",
        r"^tests/conftest\.py$",
        r"^tests/excepciones\.py$",
        r"^tests/test_[^/]+\.py$",
        r"^tests/(unit|integration|e2e|frontend)/(.+/)?[^/]+\.py$",
        r"^tests/(docs|scripts|deploy)/(__init__|[^/]+)\.py$",
        r"^tests/frontend/js/[^/]+\.test\.mjs$",
    )
)


def find_project_root() -> Path:
    return RAIZ


def _load_exceptions(regla: str | None = None) -> tuple[list[dict[str, str]], list[str]]:
    exc_file = TESTS / "excepciones.py"
    if not exc_file.exists():
        return [], []
    spec = importlib.util.spec_from_file_location("_project_excepciones", exc_file)
    if spec is None or spec.loader is None:
        return [], [f"[EXCEPCIONES] No se pudo cargar {_rel(exc_file)}."]
    module = importlib.util.module_from_spec(spec)
    sys.modules["_project_excepciones"] = module
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        return [], [f"[EXCEPCIONES] Error al importar tests/excepciones.py: {exc}"]
    raw = getattr(module, "EXCEPCIONES", ())
    items: list[dict[str, str]] = []
    for entry in raw:
        item = {
            "regla": str(getattr(entry, "regla", "")),
            "ruta": str(getattr(entry, "ruta", "")),
            "motivo": str(getattr(entry, "motivo", "")),
            "issue": str(getattr(entry, "issue", "")),
        }
        if regla is None or item["regla"] == regla:
            items.append(item)
    return items, []


def _match_exception(
    rel_path: str, exceptions: list[dict[str, str]], used: set[tuple[str, str]]
) -> bool:
    normalized = rel_path.rstrip("/")
    for exc in exceptions:
        ruta = exc["ruta"]
        if ruta.endswith("/"):
            prefix = ruta.rstrip("/")
            if normalized == prefix or normalized.startswith(prefix + "/"):
                used.add((exc["regla"], ruta))
                return True
        elif normalized == ruta:
            used.add((exc["regla"], ruta))
            return True
    return False


def _expired_exception_errors(
    exceptions: list[dict[str, str]], used: set[tuple[str, str]]
) -> list[str]:
    return [
        f"[EXCEPCIÓN CADUCADA] '{exc['ruta']}' en tests/excepciones.py para '{exc['regla']}' "
        "ya cumple o no existe; borrala de tests/excepciones.py."
        for exc in exceptions
        if (exc["regla"], exc["ruta"]) not in used
    ]


def _base_name(base: ast.expr) -> str:
    if isinstance(base, ast.Name):
        return base.id
    if isinstance(base, ast.Attribute):
        return base.attr
    if isinstance(base, ast.Subscript):
        return _base_name(base.value)
    return ""


def test_sin_salto_de_capa_routers_y_cli() -> None:
    """Regla 5: routers y CLI no importan src.domain.*.services directamente."""
    exceptions, errors = _load_exceptions("test_sin_salto_de_capa_routers_y_cli")
    used: set[tuple[str, str]] = set()
    patron_dom_srv = re.compile(r"^src\.domain\.[^.]+\.services(\.|$)")
    for p in _src():
        rel = _rel(p)
        if not (
            rel.startswith("src/infrastructure/fastapi/routers/")
            or rel.startswith("src/infrastructure/cli/")
        ):
            continue
        if _match_exception(rel, exceptions, used):
            continue
        arbol = ast.parse(p.read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            if not isinstance(nodo, (ast.Import, ast.ImportFrom)):
                continue
            mod = (
                nodo.module or ""
                if isinstance(nodo, ast.ImportFrom)
                else ",".join(a.name for a in nodo.names)
            )
            for m in mod.split(","):
                if patron_dom_srv.match(m.strip()):
                    errors.append(
                        f"[SALTO DE CAPA] {rel}:{nodo.lineno} importa '{m.strip()}' directamente."
                    )
    errors.extend(_expired_exception_errors(exceptions, used))
    assert not errors, "\n".join(errors)


def test_ports_hygiene() -> None:
    """Higiene de puertos: domain/*/ports.py solo declara Protocol/ABC *Repository o *Gateway."""
    exceptions, errors = _load_exceptions("test_ports_hygiene")
    used: set[tuple[str, str]] = set()
    for p in _py(SRC / "domain"):
        rel = _rel(p)
        if not (rel.endswith("/ports.py") or "/ports/" in rel):
            continue
        if _match_exception(rel, exceptions, used):
            continue
        arbol = ast.parse(p.read_text(encoding="utf-8"))
        for nodo in arbol.body:
            if not isinstance(nodo, ast.ClassDef):
                continue
            bases = {_base_name(b) for b in nodo.bases}
            if not (bases & {"Protocol", "ABC"}):
                errors.append(f"[PORTS] {rel}:{nodo.lineno} '{nodo.name}' no hereda Protocol/ABC.")
            if not nodo.name.endswith(("Repository", "Gateway")):
                errors.append(
                    f"[PORTS] {rel}:{nodo.lineno} '{nodo.name}' debe terminar en Repository/Gateway."
                )
    errors.extend(_expired_exception_errors(exceptions, used))
    assert not errors, "\n".join(errors)


def test_jinja2_isolation() -> None:
    """Regla 10: Jinja2 solo en infrastructure/plantillas/, sin TemplateResponse ni HTML literal."""
    exceptions, errors = _load_exceptions("test_jinja2_isolation")
    used: set[tuple[str, str]] = set()
    html_pattern = re.compile(r"<!doctype|<html\b", re.IGNORECASE)
    for p in _src():
        rel = _rel(p)
        if _match_exception(rel, exceptions, used):
            continue
        arbol = ast.parse(p.read_text(encoding="utf-8"))
        in_plantillas = rel.startswith("src/infrastructure/plantillas/")
        for mod in _modulos_importados(p):
            if not in_plantillas and (mod == "jinja2" or mod.startswith("jinja2.")):
                errors.append(f"[JINJA2] {rel} importa '{mod}' fuera de plantillas/.")
            if mod == "fastapi.templating" or mod.startswith("fastapi.templating."):
                errors.append(f"[JINJA2] {rel} importa '{mod}' (prohibido).")
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Name) and nodo.id in ("Jinja2Templates", "TemplateResponse"):
                errors.append(f"[JINJA2] {rel}:{nodo.lineno} usa '{nodo.id}'.")
            elif (
                isinstance(nodo, ast.Constant)
                and isinstance(nodo.value, str)
                and html_pattern.search(nodo.value)
            ):
                errors.append(f"[HTML LITERAL] {rel}:{nodo.lineno} contiene <!DOCTYPE o <html.")
    errors.extend(_expired_exception_errors(exceptions, used))
    assert not errors, "\n".join(errors)


def test_arbol_canonico() -> None:
    """Regla 9: Cada archivo de src/ y tests/ coincide con el árbol canónico o excepciones."""
    exceptions, errors = _load_exceptions("test_arbol_canonico")
    used: set[tuple[str, str]] = set()
    for base in (SRC, TESTS):
        for current_root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", ".pytest_cache", ".ruff_cache")]
            for file in files:
                if file.endswith(".pyc"):
                    continue
                rel = (Path(current_root) / file).relative_to(RAIZ).as_posix()
                if any(pat.match(rel) for pat in _ARBOL_PATTERNS):
                    continue
                if _match_exception(rel, exceptions, used):
                    continue
                errors.append(f"[ÁRBOL] '{rel}' fuera del árbol canónico y sin excepción.")
    errors.extend(_expired_exception_errors(exceptions, used))
    assert not errors, "\n".join(errors)


def test_excepciones_validas() -> None:
    """Regla 9: Toda excepción en tests/excepciones.py es válida y sin duplicados."""
    exceptions, errors = _load_exceptions()
    valid_tests = {
        nodo.name
        for p in _py(TESTS)
        if p.name.startswith("test_")
        for nodo in ast.walk(ast.parse(p.read_text(encoding="utf-8")))
        if isinstance(nodo, ast.FunctionDef) and nodo.name.startswith("test_")
    }
    seen: set[tuple[str, str]] = set()
    issue_re = re.compile(r"^https?://\S+/issues/\d+/?$")
    for exc in exceptions:
        regla, ruta, issue = exc["regla"], exc["ruta"], exc["issue"]
        if regla not in valid_tests:
            errors.append(f"[EXCEPCIÓN] Regla '{regla}' inexistente.")
        target = RAIZ / ruta.rstrip("/")
        if (ruta.endswith("/") and not target.is_dir()) or (
            not ruta.endswith("/") and not target.exists()
        ):
            errors.append(f"[EXCEPCIÓN] Ruta '{ruta}' inexistente.")
        if not issue_re.match(issue):
            errors.append(f"[EXCEPCIÓN] Issue '{issue}' inválido.")
        if (regla, ruta) in seen:
            errors.append(f"[EXCEPCIÓN] Duplicada ({regla}, {ruta}).")
        seen.add((regla, ruta))
    assert not errors, "\n".join(errors)


def test_sin_carpetas_vacias() -> None:
    """Regla 9: Sin .gitkeep/.keep ni paquetes con solo __init__.py salvo excepciones."""
    exceptions, errors = _load_exceptions("test_sin_carpetas_vacias")
    used: set[tuple[str, str]] = set()
    res = subprocess.run(
        ["git", "-C", str(RAIZ), "ls-files"], capture_output=True, text=True, check=False
    )
    if res.returncode == 0:
        for rel in res.stdout.splitlines():
            if Path(rel).name in (".gitkeep", ".keep") and not _match_exception(
                rel, exceptions, used
            ):
                errors.append(f"[CARPETA VACÍA] '{rel}' prohibido.")
    for base in (SRC, TESTS):
        for current_root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", ".pytest_cache", ".ruff_cache")]
            if files == ["__init__.py"] and not dirs:
                rel_dir = Path(current_root).relative_to(RAIZ).as_posix() + "/"
                if not _match_exception(rel_dir, exceptions, used):
                    errors.append(f"[CARPETA VACÍA] '{rel_dir}' solo contiene __init__.py.")
    errors.extend(_expired_exception_errors(exceptions, used))
    assert not errors, "\n".join(errors)
