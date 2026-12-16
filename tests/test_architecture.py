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
import sys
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
            mods.update(a.name for a in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.level == 0:
            mods.add(nodo.module)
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
                    and mod.split(".")[1] not in (contexto, "catalogo")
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
    "init_vacio": frozenset(
        {
            "src/adapters/__init__.py",
            "src/adapters/asistente/__init__.py",
            "src/adapters/asistente/controllers/__init__.py",
            "src/adapters/asistente/gateways/__init__.py",
            "src/adapters/costeo/__init__.py",
            "src/adapters/costeo/gateways/__init__.py",
            "src/adapters/cotizaciones/__init__.py",
            "src/adapters/cotizaciones/gateways/__init__.py",
            "src/adapters/cotizaciones/gateways/bandeja/__init__.py",
            "src/adapters/cotizaciones/gateways/correo/__init__.py",
            "src/adapters/cotizaciones/gateways/precios/__init__.py",
            "src/adapters/cotizaciones/gateways/resenas/__init__.py",
            "src/adapters/cotizaciones/gateways/verificacion/__init__.py",
            "src/adapters/cotizaciones/view_models/__init__.py",
            "src/adapters/integracion_xubio/__init__.py",
            "src/adapters/precios/__init__.py",
            "src/adapters/precios/gateways/__init__.py",
            "src/adapters/presupuestos/__init__.py",
            "src/application/__init__.py",
            "src/application/asistente/__init__.py",
            "src/application/asistente/gateways/__init__.py",
            "src/application/asistente/use_cases/__init__.py",
            "src/application/costeo/__init__.py",
            "src/application/costeo/use_cases/__init__.py",
            "src/application/cotizaciones/__init__.py",
            "src/application/cotizaciones/dtos/__init__.py",
            "src/application/cotizaciones/gateways/__init__.py",
            "src/application/cotizaciones/mappers/__init__.py",
            "src/application/cotizaciones/use_cases/__init__.py",
            "src/application/integracion_xubio/__init__.py",
            "src/application/precios/__init__.py",
            "src/application/precios/use_cases/__init__.py",
            "src/application/presupuestos/__init__.py",
            "src/infrastructure/__init__.py",
            "src/infrastructure/composicion/__init__.py",
            "src/infrastructure/fastapi/__init__.py",
            "src/infrastructure/fastapi/routers/__init__.py",
            "src/infrastructure/settings/__init__.py",
            "src/infrastructure/sqlite/__init__.py",
            "tests/__init__.py",
            "tests/adapters/__init__.py",
            "tests/api/__init__.py",
            "tests/application/__init__.py",
            "tests/arquitectura/__init__.py",
            "tests/asistente/__init__.py",
            "tests/catalogo/__init__.py",
            "tests/composicion/__init__.py",
            "tests/concurrencia/__init__.py",
            "tests/deploy/__init__.py",
            "tests/domain/__init__.py",
            "tests/e2e/__init__.py",
            "tests/frontend/__init__.py",
            "tests/infrastructure/__init__.py",
            "tests/presupuestador/__init__.py",
            "tests/presupuestador/costeo/__init__.py",
            "tests/presupuestador/costeo/capacidad/__init__.py",
            "tests/presupuestador/costeo/costos_fijos/__init__.py",
            "tests/presupuestador/costeo/financieros/__init__.py",
            "tests/presupuestador/costeo/produccion/__init__.py",
            "tests/presupuestador/costeo/sistemas/__init__.py",
            "tests/presupuestador/costeo/valores/__init__.py",
            "tests/presupuestador/precios/__init__.py",
            "tests/remuneraciones/__init__.py",
            "tests/tools/__init__.py",
            "tests/widget/__init__.py",
        }
    ),
    "frameworks": frozenset(
        {
            "src/adapters/asistente/controllers/agent_bot.py:fastapi",
            "src/adapters/asistente/controllers/agent_bot.py:fastapi.responses",
            "src/adapters/asistente/controllers/api.py:fastapi",
            "src/adapters/asistente/controllers/api.py:fastapi.responses",
            "src/adapters/asistente/controllers/chatwoot_rutas.py:fastapi",
            "src/adapters/asistente/controllers/chatwoot_rutas.py:fastapi.responses",
            "src/adapters/asistente/controllers/contacto.py:fastapi",
            "src/adapters/asistente/controllers/contacto.py:fastapi.responses",
            "src/adapters/asistente/controllers/errores_widget.py:fastapi",
            "src/adapters/asistente/controllers/errores_widget.py:fastapi.responses",
            "src/adapters/asistente/controllers/metricas.py:fastapi",
            "src/adapters/asistente/controllers/metricas.py:fastapi.responses",
            "src/adapters/asistente/controllers/modo_chatwoot.py:fastapi.responses",
        }
    ),
    "direccion_dependencias": frozenset(),
    "estructura_tests": frozenset(
        {
            "tests/adapters/",
            "tests/api/",
            "tests/application/",
            "tests/arquitectura/",
            "tests/asistente/",
            "tests/catalogo/",
            "tests/composicion/",
            "tests/concurrencia/",
            "tests/domain/",
            "tests/estricto.py",
            "tests/infrastructure/",
            "tests/presupuestador/",
            "tests/remuneraciones/",
            "tests/test_aislamiento.py",
            "tests/test_config.py",
            "tests/test_estricto.py",
            "tests/test_licencias.py",
            "tests/test_parametros_no_versionados.py",
            "tests/test_umbral_cobertura.py",
            "tests/tools/",
            "tests/widget/",
        }
    ),
    "sufijo_usecase": frozenset(
        {
            "src/application/asistente/use_cases/conversar.py:Conversar",
            "src/application/asistente/use_cases/conversar.py:Turno",
            "src/application/asistente/use_cases/registrar_lead.py:RegistrarLeadAsistente",
            "src/application/asistente/use_cases/registrar_lead.py:ResultadoCotizacionExterna",
            "src/application/asistente/use_cases/registrar_lead.py:ResultadoLead",
            "src/application/costeo/use_cases/costo_de_combinacion.py:CostoDeCombinacion",
            "src/application/costeo/use_cases/ruta_de_combinacion.py:RepositorioDeRutasLectura",
            "src/application/cotizaciones/use_cases/clics_whatsapp.py:ContarClicWhatsapp",
            "src/application/cotizaciones/use_cases/clientes_presupuestos.py:Cliente",
            "src/application/cotizaciones/use_cases/clientes_presupuestos.py:ClientesPort",
            "src/application/cotizaciones/use_cases/clientes_presupuestos.py:LineaDePresupuesto",
            "src/application/cotizaciones/use_cases/clientes_presupuestos.py:Presupuesto",
            "src/application/cotizaciones/use_cases/clientes_presupuestos.py:PresupuestosPort",
            "src/application/cotizaciones/use_cases/envio_mails.py:EnviadorDeMails",
            "src/application/cotizaciones/use_cases/estimar_valor.py:EstimarValorConversion",
            "src/application/cotizaciones/use_cases/reenviar_pendientes.py:ReenviarPendientes",
            "src/application/cotizaciones/use_cases/reenviar_pendientes.py:Resumen",
            "src/application/cotizaciones/use_cases/registrar_cotizacion.py:Entrada",
            "src/application/cotizaciones/use_cases/registrar_cotizacion.py:Politica",
            "src/application/cotizaciones/use_cases/registrar_cotizacion.py:RegistrarCotizacion",
            "src/application/precios/use_cases/precios_costo_mas_margen.py:PreciosCostoMasMargen",
            "src/application/precios/use_cases/valores_de_lista.py:ConRespaldo",
            "src/application/precios/use_cases/valores_de_lista.py:FuenteDeValores",
            "src/application/precios/use_cases/valores_de_lista.py:MargenDeLista",
            "src/application/precios/use_cases/valores_de_lista.py:ValoresDeLista",
        }
    ),
    "execute_usecase": frozenset(
        {
            "src/application/asistente/use_cases/conversar.py:Conversar sin execute",
            "src/application/asistente/use_cases/conversar.py:Turno sin execute",
            "src/application/asistente/use_cases/registrar_lead.py:RegistrarLeadAsistente sin execute",
            "src/application/asistente/use_cases/registrar_lead.py:ResultadoCotizacionExterna sin execute",
            "src/application/asistente/use_cases/registrar_lead.py:ResultadoLead sin execute",
            "src/application/costeo/use_cases/costo_de_combinacion.py:CostoDeCombinacion sin execute",
            "src/application/costeo/use_cases/costo_de_combinacion.py:formato_de_combinacion() (función, no clase)",
            "src/application/costeo/use_cases/ruta_de_combinacion.py:RepositorioDeRutasLectura sin execute",
            "src/application/costeo/use_cases/ruta_de_combinacion.py:costo_corte_e1() (función, no clase)",
            "src/application/costeo/use_cases/ruta_de_combinacion.py:costo_de_bolsa_por_ruta() (función, no clase)",
            "src/application/costeo/use_cases/ruta_de_combinacion.py:nombre_ruta_por_defecto() (función, no clase)",
            "src/application/cotizaciones/use_cases/clics_whatsapp.py:ContarClicWhatsapp sin execute",
            "src/application/cotizaciones/use_cases/clientes_presupuestos.py:Cliente sin execute",
            "src/application/cotizaciones/use_cases/clientes_presupuestos.py:ClientesPort sin execute",
            "src/application/cotizaciones/use_cases/clientes_presupuestos.py:LineaDePresupuesto sin execute",
            "src/application/cotizaciones/use_cases/clientes_presupuestos.py:Presupuesto sin execute",
            "src/application/cotizaciones/use_cases/clientes_presupuestos.py:PresupuestosPort sin execute",
            "src/application/cotizaciones/use_cases/envio_mails.py:EnviadorDeMails sin execute",
            "src/application/cotizaciones/use_cases/envio_mails.py:confirmacion_permitida() (función, no clase)",
            "src/application/cotizaciones/use_cases/estimar_valor.py:CanalSinEstrategia sin execute",
            "src/application/cotizaciones/use_cases/estimar_valor.py:EstimarValorConversion sin execute",
            "src/application/cotizaciones/use_cases/reenviar_pendientes.py:ReenviarPendientes sin execute",
            "src/application/cotizaciones/use_cases/reenviar_pendientes.py:Resumen sin execute",
            "src/application/cotizaciones/use_cases/registrar_cotizacion.py:Entrada sin execute",
            "src/application/cotizaciones/use_cases/registrar_cotizacion.py:Politica sin execute",
            "src/application/cotizaciones/use_cases/registrar_cotizacion.py:RegistrarCotizacion sin execute",
            "src/application/precios/use_cases/lista_intercambio.py:generar_lista() (función, no clase)",
            "src/application/precios/use_cases/lista_intercambio.py:precios_por_codigo() (función, no clase)",
            "src/application/precios/use_cases/precios_costo_mas_margen.py:PreciosCostoMasMargen sin execute",
            "src/application/precios/use_cases/valores_de_lista.py:ConRespaldo sin execute",
            "src/application/precios/use_cases/valores_de_lista.py:FuenteDeValores sin execute",
            "src/application/precios/use_cases/valores_de_lista.py:MargenDeLista sin execute",
            "src/application/precios/use_cases/valores_de_lista.py:ValorDeListaInvalido sin execute",
            "src/application/precios/use_cases/valores_de_lista.py:ValoresDeLista sin execute",
            "src/application/precios/use_cases/valores_de_lista.py:bases_del_catalogo() (función, no clase)",
            "src/application/precios/use_cases/valores_de_lista.py:clave_base() (función, no clase)",
            "src/application/precios/use_cases/valores_de_lista.py:claves_de_lista() (función, no clase)",
            "src/application/precios/use_cases/valores_de_lista.py:leer_valores_de_lista() (función, no clase)",
            "src/application/precios/use_cases/valores_de_lista.py:validar_contenido() (función, no clase)",
            "src/application/precios/use_cases/valores_de_lista.py:version_de_valores() (función, no clase)",
        }
    ),
    "sufijo_dto": frozenset(
        {
            "src/application/cotizaciones/dtos/cotizacion.py:Mensaje",
            "src/application/cotizaciones/dtos/cotizacion.py:Registro",
            "src/application/cotizaciones/dtos/cotizacion.py:Resultado",
        }
    ),
    "sufijo_mapper": frozenset(),
    "sufijo_controller": frozenset(
        {
            "src/adapters/asistente/controllers/agent_bot.py:PoliticaWhatsApp",
            "src/adapters/asistente/controllers/api.py:Mensaje",
            "src/adapters/asistente/controllers/api.py:NuevaConversacion",
            "src/adapters/asistente/controllers/chatwoot_rutas.py:NotificadorWs",
            "src/adapters/asistente/controllers/contacto.py:ContactoAsistente",
            "src/adapters/asistente/controllers/decision_agent_bot.py:Decision",
            "src/adapters/asistente/controllers/estados_bot.py:AlmacenDatosBot",
            "src/adapters/asistente/controllers/estados_bot.py:EstadoBot",
            "src/adapters/asistente/controllers/estados_bot.py:EstadoCompartidoBot",
            "src/adapters/asistente/controllers/estados_bot.py:EstadosBot",
            "src/adapters/asistente/controllers/estados_bot.py:EstadosBotMemoria",
            "src/adapters/asistente/controllers/estados_bot.py:EstadosBotSobreAlmacen",
            "src/adapters/asistente/controllers/metricas.py:AlmacenContadores",
            "src/adapters/asistente/controllers/metricas.py:Contadores",
        }
    ),
    "sufijo_presenter": frozenset(),
    "sufijo_gateway": frozenset(
        {
            "src/adapters/asistente/gateways/agent_bot_http.py:AdaptadorAgentBotHttp",
            "src/adapters/asistente/gateways/audio_wav.py:AdaptadorAudioWav",
            "src/adapters/asistente/gateways/chatwoot_http.py:AdaptadorChatwootHttp",
            "src/adapters/costeo/gateways/config_mysql.py:ConfiguracionMysql",
            "src/adapters/costeo/gateways/gastos_xubio.py:ClienteAsientosXubio",
            "src/adapters/costeo/gateways/gastos_xubio.py:FuenteDeGastosXubio",
            "src/adapters/costeo/gateways/gastos_xubio.py:NoAutorizado",
            "src/adapters/costeo/gateways/parametros_combinacion_json.py:ParametrosDeCombinacionJson",
            "src/adapters/costeo/gateways/parametros_json.py:ParametrosJson",
            "src/adapters/costeo/gateways/produccion_csv.py:ProduccionDesdeCsv",
            "src/adapters/costeo/gateways/repositorio_rutas.py:RepositorioDeRutas",
            "src/adapters/costeo/gateways/repositorio_valores_memoria.py:RepositorioDeValoresEnMemoria",
            "src/adapters/costeo/gateways/repositorio_valores_sql.py:RepositorioDeValoresSQL",
            "src/adapters/cotizaciones/gateways/bandeja/memoria.py:BandejaDeSalidaEnMemoria",
            "src/adapters/cotizaciones/gateways/correo/smtp.py:CorreoSMTP",
            "src/adapters/cotizaciones/gateways/precios/cliente_xubio_oficial.py:ClienteXubioOficialHttp",
            "src/adapters/cotizaciones/gateways/precios/correspondencia.py:Correspondencia",
            "src/adapters/cotizaciones/gateways/precios/precios_xubio.py:ClienteXubioHttp",
            "src/adapters/cotizaciones/gateways/precios/precios_xubio.py:PreciosXubio",
            "src/adapters/cotizaciones/gateways/precios/sin_precios.py:SinPrecios",
            "src/adapters/cotizaciones/gateways/resenas/google_places.py:ClientePlacesHttp",
            "src/adapters/cotizaciones/gateways/resenas/google_places.py:ResenasGooglePlaces",
            "src/adapters/cotizaciones/gateways/resenas/google_places.py:SinResenas",
            "src/adapters/cotizaciones/gateways/verificacion/turnstile.py:VerificadorTurnstile",
            "src/adapters/cotizaciones/gateways/xubio/clientes_http.py:ClienteLeido",
            "src/adapters/cotizaciones/gateways/xubio/clientes_http.py:ClientesXubioHttp",
            "src/adapters/cotizaciones/gateways/xubio/clientes_presupuestos_memoria.py:ClientesEnMemoria",
            "src/adapters/cotizaciones/gateways/xubio/clientes_presupuestos_memoria.py:PresupuestosEnMemoria",
            "src/adapters/cotizaciones/gateways/xubio/presupuestos_http.py:LineaParaXubio",
            "src/adapters/cotizaciones/gateways/xubio/presupuestos_http.py:MaestroFaltante",
            "src/adapters/cotizaciones/gateways/xubio/presupuestos_http.py:PresupuestoParaXubio",
            "src/adapters/cotizaciones/gateways/xubio/presupuestos_http.py:PresupuestosXubioHttp",
            "src/adapters/cotizaciones/gateways/xubio/presupuestos_http.py:ProductoParaPresupuesto",
            "src/adapters/cotizaciones/gateways/xubio/presupuestos_http.py:Supuestos",
            "src/adapters/precios/gateways/parametros_precios.py:ParametrosDePrecios",
            "src/adapters/precios/gateways/productos_xubio.py:ProductosXubioHttp",
            "src/adapters/precios/gateways/referencias.py:ReferenciaAutomatica",
            "src/adapters/precios/gateways/referencias.py:ReferenciaManual",
            "src/adapters/precios/gateways/stock_xubio.py:StockXubioHttp",
            "src/adapters/precios/gateways/valores_lista.py:ValoresEnMemoria",
        }
    ),
    "sufijo_repository": frozenset(
        {
            "src/domain/asistente/repositories.py:RepositorioConversaciones",
            "src/domain/costeo/repositories.py:FuenteDeGastos",
            "src/domain/costeo/repositories.py:FuenteDeGastosFinancieros",
            "src/domain/costeo/repositories.py:ParametrosDeCombinacion",
            "src/domain/costeo/repositories.py:ParametrosDeCosteo",
            "src/domain/costeo/repositories.py:ParametrosDeManoDeObra",
            "src/domain/costeo/repositories.py:ParametrosDePegamento",
            "src/domain/costeo/repositories.py:ParametrosDelCosteador",
            "src/domain/costeo/repositories.py:PoliticaDeCapacidadNormal",
            "src/domain/costeo/repositories.py:ProduccionHistorica",
            "src/domain/costeo/repositories.py:RepositorioDeValores",
            "src/domain/costeo/repositories.py:SistemaDeCosto",
            "src/domain/precios/repositories.py:ProductosPort",
            "src/domain/precios/repositories.py:StockPort",
            "src/domain/remuneraciones/repositories.py:FuenteDeSalarios",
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


def test_detecta_frameworks_fuera_de_infra_y_gateways(arbol: Path) -> None:
    _escribir(arbol, "src/adapters/x/controllers/c.py", "from fastapi import APIRouter\n")
    _escribir(arbol, "src/adapters/x/gateways/g.py", "import httpx\n")
    _escribir(arbol, "src/infrastructure/fastapi/r.py", "import fastapi\n")
    assert v_frameworks() == ["src/adapters/x/controllers/c.py:fastapi"]


def test_detecta_dependencia_hacia_afuera_y_entre_contextos(arbol: Path) -> None:
    _escribir(arbol, "src/domain/cotizaciones/services.py", "from application.x import y\n")
    _escribir(arbol, "src/domain/cotizaciones/entities.py", "from domain.costeo import z\n")
    _escribir(arbol, "src/domain/catalogo/vo.py", "from domain.cotizaciones import w\n")
    _escribir(arbol, "src/application/a/use_cases/u.py", "from adapters.x import q\n")
    assert v_direccion_dependencias() == [
        "src/application/a/use_cases/u.py:adapters.x",
        "src/domain/catalogo/vo.py:domain.cotizaciones",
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
