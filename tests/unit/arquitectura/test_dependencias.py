# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/arquitectura/test_dependencias.py
"""Test de arquitectura (SPEC 12): las dependencias apuntan hacia adentro.

Reglas:
- `catalogo` (núcleo compartido) importa solo la biblioteca estándar y a sí mismo.
- `presupuestador/<contexto>/dominio` importa solo la biblioteca estándar, `catalogo` y
  su propio `dominio`. Nada de otros contextos, otras capas ni frameworks.
- `presupuestador/<contexto>/aplicacion` importa lo mismo, más su propia `aplicacion`.
- `presupuestador/<contexto>/adaptadores` puede usar frameworks, pero no otros contextos.
- Ningún contexto puede importar otros contextos del presupuestador, salvo por `catalogo`.
- `cotizaciones` y `presupuestador` no se importan entre sí (solo se comparte `catalogo`).
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterator
from pathlib import Path

SRC = Path(__file__).resolve().parents[3] / "src"


def _imports(paquete: str) -> Iterator[tuple[str, str]]:
    """Pares (módulo que importa, módulo importado) de todo el paquete."""
    for archivo in sorted(p for raiz in _rutas_del_paquete(paquete) for p in raiz.rglob("*.py")):
        partes = list(archivo.relative_to(SRC).with_suffix("").parts)
        if partes[-1] == "__init__":
            partes.pop()
        origen = ".".join(partes)
        arbol = ast.parse(archivo.read_text(encoding="utf-8"), filename=str(archivo))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                for alias in nodo.names:
                    yield origen, alias.name.removeprefix("src.")
            elif isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.level == 0:
                yield origen, nodo.module.removeprefix("src.")


# Nombres en inglés (#375) equivalentes a los de la regla: se normalizan antes de comparar.
SINONIMOS_DE_CAPA = {"domain": "dominio", "application": "aplicacion", "adapters": "adaptadores"}

CAPAS_PERMITIDAS = {
    "dominio": {"dominio"},
    "aplicacion": {"dominio", "aplicacion"},
    "adaptadores": {"dominio", "aplicacion", "adaptadores"},
}


def _canonico(modulo: str) -> str:
    """`domain.<contexto>.x` es el dominio de `presupuestador.<contexto>`: se compara como tal."""
    partes = modulo.split(".")
    if partes[:2] == ["domain", "compartido"]:
        # Núcleo compartido (#586, M1): domain/compartido es el mismo `catalogo` de la regla.
        return ".".join(partes[1:])
    if partes[:2] == ["domain", "cotizaciones"]:
        # Dominio de cotizaciones (#586, fase 5a): es el contexto `cotizaciones` de la regla.
        return ".".join(["cotizaciones", *partes[2:]])
    if partes[:2] == ["application", "cotizaciones"]:
        # Aplicación de cotizaciones (#586, fase 5b): se compara como `cotizaciones.application`.
        return ".".join(["cotizaciones", "application", *partes[2:]])
    if partes[:4] == ["infrastructure", "fastapi", "routers", "asistente"]:
        return ".".join(["asistente", "infrastructure", *partes[4:]])
    if (
        partes[:2] == ["infrastructure", "fastapi"]
        or partes[:2] == ["infrastructure", "settings"]
        or partes[:2] == ["infrastructure", "operacion"]
    ):
        # Infraestructura de cotizaciones (#586, fase 5d): fastapi, settings y operacion.
        return ".".join(["cotizaciones", "infrastructure", *partes[2:]])
    if partes[:2] == ["adapters", "cotizaciones"]:
        # Adaptadores de cotizaciones (#586, fase 5c): se compara como `cotizaciones.adapters`.
        return ".".join(["cotizaciones", "adapters", *partes[2:]])
    if partes[0] == "domain" and len(partes) >= 2:
        return ".".join(["presupuestador", partes[1], "dominio", *partes[2:]])
    # Capas por contexto del presupuestador (#586, fase 4d): application/adapters/<ctx>.
    if (
        partes[0] in CAPAS_DEL_PRESUPUESTADOR
        and len(partes) >= 2
        and partes[1] in CONTEXTOS_PRESUPUESTADOR
    ):
        capa = SINONIMOS_DE_CAPA[partes[0]]
        return ".".join(["presupuestador", partes[1], capa, *partes[2:]])
    return modulo


CONTEXTOS_PRESUPUESTADOR = ("costeo", "precios", "presupuestos", "integracion_xubio")
CAPAS_DEL_PRESUPUESTADOR = ("application", "adapters")


def _rutas_del_paquete(paquete: str) -> list[Path]:
    """Carpetas de src que forman un paquete. El presupuestador ya no es una carpeta: son sus
    contextos dentro de application/ y adapters/ (domain/ se revisa aparte)."""
    if paquete == "cotizaciones":
        return [
            SRC / "domain" / "cotizaciones",
            SRC / "application" / "cotizaciones",
            SRC / "adapters" / "cotizaciones",
            SRC / "infrastructure" / "fastapi",
            SRC / "infrastructure" / "settings",
            SRC / "infrastructure" / "operacion",
        ]
    if paquete == "presupuestador":
        return [
            SRC / capa / contexto
            for capa in CAPAS_DEL_PRESUPUESTADOR
            for contexto in CONTEXTOS_PRESUPUESTADOR
            if (SRC / capa / contexto).is_dir()
        ]
    return [SRC / paquete]


def infraccion(origen: str, destino: str) -> str | None:
    """Motivo por el que `origen` no puede importar `destino`, o None si está permitido."""
    origen, destino = _canonico(origen), _canonico(destino)
    top_origen = origen.split(".")[0]
    top_destino = destino.split(".")[0]
    if top_destino in sys.stdlib_module_names or top_destino == "compartido":
        return None
    if top_origen == "compartido":
        return _no(origen, destino, "el núcleo solo importa biblioteca estándar")
    if top_origen == "presupuestador":
        return _infraccion_presupuestador(origen, destino)
    if top_origen == "cotizaciones" and top_destino == "presupuestador":
        return _no(origen, destino, "cotizaciones no conoce el presupuestador")
    return None


def _infraccion_presupuestador(origen: str, destino: str) -> str | None:
    partes_o = origen.split(".")
    if len(partes_o) < 3:
        return None  # __init__ de la raíz o de un contexto: no importan nada
    contexto = partes_o[1]
    capa = SINONIMOS_DE_CAPA.get(partes_o[2], partes_o[2])
    partes_d = destino.split(".")
    if partes_d[0] == "cotizaciones":
        return _no(origen, destino, "el presupuestador no conoce cotizaciones")
    if partes_d[0] == "presupuestador":
        if len(partes_d) < 3 or partes_d[1] != contexto:
            return _no(origen, destino, "otro contexto del presupuestador")
        capa_destino = SINONIMOS_DE_CAPA.get(partes_d[2], partes_d[2])
        if capa_destino not in CAPAS_PERMITIDAS.get(capa, {capa}):
            return _no(origen, destino, f"la capa {capa} no importa la capa {capa_destino}")
        return None
    if capa in CAPAS_PERMITIDAS and capa != "adaptadores":
        return _no(origen, destino, f"la capa {capa} no importa nada de afuera")
    return None


def _no(origen: str, destino: str, motivo: str = "no permitido") -> str:
    return f"{origen} importa {destino}: {motivo}"


def _violaciones(paquete: str) -> list[str]:
    return [
        motivo
        for origen, destino in _imports(paquete)
        if (motivo := infraccion(origen, destino)) is not None
    ]


def test_catalogo_solo_importa_biblioteca_estandar_y_a_si_mismo() -> None:
    assert _violaciones("domain/compartido") == []


def test_presupuestador_respeta_las_capas_y_los_contextos() -> None:
    assert _violaciones("presupuestador") == []


def test_el_dominio_por_contexto_respeta_las_mismas_reglas() -> None:
    assert _violaciones("domain") == []


def test_cotizaciones_y_presupuestador_no_se_importan() -> None:
    assert [v for v in _violaciones("cotizaciones") if "presupuestador" in v] == []


def test_la_regla_detecta_las_infracciones_del_dominio_por_contexto() -> None:
    assert infraccion("domain.precios.services", "domain.costeo.services") is not None
    assert infraccion("domain.precios.services", "cotizaciones.application.x") is not None
    assert infraccion("domain.precios.services", "domain.precios.value_objects") is None


def test_la_regla_detecta_las_infracciones() -> None:
    # Autotest: la regla no puede quedar vacía por error.
    assert infraccion("presupuestador.costeo.dominio.m", "fastapi") is not None
    assert (
        infraccion("presupuestador.costeo.application.m", "presupuestador.costeo.adapters.x")
        is not None
    )
    assert infraccion("presupuestador.costeo.adapters.m", "domain.precios") is not None
    assert infraccion("cotizaciones.m", "presupuestador.costeo.dominio") is not None
    assert infraccion("presupuestador.costeo.dominio.m", "cotizaciones.m") is not None
    assert infraccion("compartido.value_objects", "dataclasses") is None
    assert infraccion("compartido.value_objects", "fastapi") is not None
    assert infraccion("presupuestador.costeo.dominio.m", "compartido.value_objects") is None
    assert (
        infraccion("presupuestador.costeo.application.m", "presupuestador.costeo.dominio.m") is None
    )
    assert infraccion("presupuestador.costeo.adapters.m", "fastapi") is None


# Excepción explícita y acotada (decisión técnica, 23/11/2026; movida a infrastructure en #586,
# fase 3): la raíz de composición es `infrastructure.composicion`, la única que importa
# `presupuestador`. Nada importa la raíz de forma estática: se carga por nombre desde
# PRECIOS_CONSTRUCTOR (infrastructure/fastapi/constructor_precios.py), validada al arrancar.
RAIZ_DE_COMPOSICION = "infrastructure.composicion"


def _es_raiz(modulo: str) -> bool:
    return modulo == RAIZ_DE_COMPOSICION or modulo.startswith(RAIZ_DE_COMPOSICION + ".")


def _origen_logico(origen: str) -> str:
    return "raiz" if _es_raiz(origen) else origen.split(".")[0]


def _paquetes_de_src() -> list[str]:
    return sorted(p.name for p in SRC.iterdir() if p.is_dir() and not p.name.startswith(("_", ".")))


def test_cotizaciones_no_importa_estaticamente_ni_composicion_ni_presupuestador() -> None:
    prohibidos = [
        f"{origen} importa {destino}"
        for origen, destino in _imports("cotizaciones")
        if _es_raiz(destino) or destino.split(".")[0] == "presupuestador"
    ]
    assert prohibidos == []


def test_solo_la_raiz_de_composicion_importa_presupuestador() -> None:
    importadores = {
        _origen_logico(origen)
        for paquete in _paquetes_de_src()
        for origen, destino in _imports(paquete)
        if destino.split(".")[0] == "presupuestador"
    }
    assert importadores <= {"presupuestador", "raiz"}


def test_nada_importa_composicion_de_forma_estatica() -> None:
    importadores = {
        _origen_logico(origen)
        for paquete in _paquetes_de_src()
        for origen, destino in _imports(paquete)
        if _es_raiz(destino)
    }
    assert importadores <= {"raiz", "infrastructure"}
