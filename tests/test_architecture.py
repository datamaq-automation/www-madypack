# SPDX-License-Identifier: AGPL-3.0-or-later
"""Validador de la plantilla de 4 círculos (docs/arquitectura/plan-reestructuracion-4-circulos.md).

Cada regla devuelve sus desvíos actuales. La lista declarada de cada regla (DESVIOS) solo puede
achicarse: un desvío nuevo falla, y un desvío ya corregido que sigue en la lista también falla.
Las excepciones declaradas (EXCEPCIONES) no se validan en ninguna regla.
"""
# La línea base lista rutas largas, una por línea.
# ruff: noqa: E501

from __future__ import annotations

import ast
from collections.abc import Callable
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]


SRC = RAIZ / "src"


TESTS = RAIZ / "tests"


EXCEPCIONES: tuple[str, ...] = (
    "src/infrastructure/operacion/",  # scripts programados: se quedan como están
    "src/application/asistente/gateways/cfg.py",  # los 14 módulos de cálculo: deuda declarada
    "src/application/asistente/gateways/dcg.py",
    "src/application/asistente/gateways/espectro.py",
    "src/application/asistente/gateways/habla.py",
    "src/application/asistente/gateways/hmm.py",
    "src/application/asistente/gateways/ir_booleano.py",
    "src/application/asistente/gateways/ir_grafos.py",
    "src/application/asistente/gateways/ir_vectorial.py",
    "src/application/asistente/gateways/morfologia.py",
    "src/application/asistente/gateways/ngrams.py",
    "src/application/asistente/gateways/pcfg_evaluacion.py",
    "src/application/asistente/gateways/segmentacion.py",
    "src/application/asistente/gateways/sintesis.py",
    "src/application/asistente/gateways/traza.py",
)


CARPETAS_DOMINIO = frozenset(
    {"entities", "value_objects", "services", "repositories", "ports", "events", "exceptions"}
)
PLANTILLA_DOMINIO = frozenset(
    {
        "entities.py",
        "value_objects.py",
        "services.py",
        "repositories.py",
        "events.py",
        "exceptions.py",
        "ports.py",
    }
)


SUBCARPETAS_APPLICATION = frozenset({"use_cases", "dtos", "mappers"})


SUBCARPETAS_ADAPTERS = frozenset({"controllers", "presenters", "gateways", "view_models"})


RAICES_SRC = frozenset({"domain", "application", "adapters", "infrastructure"})


ARCHIVOS_RAIZ_SRC = frozenset({"main.py", "__init__.py"})


CARPETAS_TESTS = frozenset({"unit", "integration", "e2e", "frontend", "deploy"})


ARCHIVOS_RAIZ_TESTS = frozenset({"__init__.py", "conftest.py", "test_architecture.py"})


FRAMEWORKS = frozenset({"fastapi", "starlette", "sqlite3", "httpx"})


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


def _modulos_importados(ruta: Path) -> set[str]:
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    mods: set[str] = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            mods.update(a.name for a in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.level == 0:
            mods.add(nodo.module)
    return mods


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
    """adapters/<contexto>/ solo tiene controllers, presenters, gateways y view_models."""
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
        "fastapi": frozenset({"routers", "dependencies.py", "dependencies", "__init__.py"}),
        "sqlite": frozenset({"models", "repositories", "__init__.py"}),
        "mysql": frozenset({"models", "repositories", "__init__.py"}),
        "settings": None,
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


REGLAS: dict[str, Callable[[], list[str]]] = {
    "raiz_src": v_raiz_src,
    "estructura_domain": v_estructura_domain,
    "estructura_application": v_estructura_application,
    "estructura_adapters": v_estructura_adapters,
    "estructura_infrastructure": v_estructura_infrastructure,
}

# Línea base: desvíos actuales por regla (Fase 0, sin cambios de código). Cada PR de la
# reestructuración debe dejar la lista estrictamente más corta; el test falla si no.
DESVIOS: dict[str, frozenset[str]] = {
    "raiz_src": frozenset(),
    "estructura_domain": frozenset(),
    "estructura_application": frozenset(
        {
            "src/application/asistente/gateways/__init__.py",
            "src/application/asistente/gateways/chatwoot.py",
            "src/application/asistente/gateways/cotizador.py",
            "src/application/asistente/gateways/reloj.py",
            "src/application/cotizaciones/gateways/__init__.py",
            "src/application/cotizaciones/gateways/estrategias.py",
            "src/application/cotizaciones/gateways/puertos.py",
        }
    ),
    "estructura_adapters": frozenset(
        {
            "src/adapters/costeo/gateways/migraciones.py (persistencia en gateways)",
            "src/adapters/costeo/gateways/repositorio_rutas.py (persistencia en gateways)",
            "src/adapters/costeo/gateways/repositorio_valores_memoria.py (persistencia en gateways)",
            "src/adapters/costeo/gateways/repositorio_valores_sql.py (persistencia en gateways)",
        }
    ),
    "estructura_infrastructure": frozenset(
        {
            "src/infrastructure/composicion/__init__.py",
            "src/infrastructure/composicion/asistente.py",
            "src/infrastructure/composicion/costo_sku.py",
            "src/infrastructure/composicion/fuente_costo_mas_margen.py",
            "src/infrastructure/composicion/fuentes_precios.py",
            "src/infrastructure/composicion/lista_intercambio.py",
            "src/infrastructure/composicion/precios.py",
            "src/infrastructure/composicion/registrar_valor_lista.py",
            "src/infrastructure/composicion/valores_lista.py",
            "src/infrastructure/fastapi/app.py",
            "src/infrastructure/fastapi/constructor_precios.py",
            "src/infrastructure/fastapi/cotizador_asistente.py",
            "src/infrastructure/fastapi/despachador.py",
            "src/infrastructure/fastapi/endurecimiento.py",
            "src/infrastructure/fastapi/ip_cliente.py",
            "src/infrastructure/sqlite/asistente.py",
            "src/infrastructure/sqlite/chatwoot.py",
            "src/infrastructure/sqlite/esquema.py",
            "src/infrastructure/sqlite/sqlite.py",
            "src/infrastructure/sqlite/utiles.py",
        }
    ),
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


def test_un_archivo_de_domain_puede_ser_carpeta_con_temas_sin_subcarpetas(arbol: Path) -> None:
    _escribir(arbol, "src/domain/cotizaciones/services/__init__.py", "")
    _escribir(arbol, "src/domain/cotizaciones/services/precio.py", "X = 1\n")
    _escribir(arbol, "src/domain/cotizaciones/services/sub/otro.py", "X = 2\n")
    _escribir(arbol, "src/domain/cotizaciones/otra/tema.py", "X = 3\n")
    assert v_estructura_domain() == [
        "src/domain/cotizaciones/otra/tema.py",
        "src/domain/cotizaciones/services/sub/otro.py",
    ]
