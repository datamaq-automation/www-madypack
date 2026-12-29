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

import pytest

SRC = Path(__file__).resolve().parents[3] / "src"


def _imports(paquete: str) -> Iterator[tuple[str, str]]:
    """Pares (módulo que importa, módulo importado) de todo el paquete."""
    yield from _imports_de(SRC, _rutas_del_paquete(paquete))


def _imports_de(src: Path, carpetas: list[Path]) -> Iterator[tuple[str, str]]:
    """`from a import b` da `a.b`: así `from src.domain import costeo` no se escapa."""
    for archivo in sorted(p for carpeta in carpetas for p in carpeta.rglob("*.py")):
        partes = list(archivo.relative_to(src).with_suffix("").parts)
        if partes[-1] == "__init__":
            partes.pop()
        origen = ".".join(partes)
        arbol = ast.parse(archivo.read_text(encoding="utf-8"), filename=str(archivo))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                for alias in nodo.names:
                    yield origen, alias.name.removeprefix("src.")
            elif isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.level == 0:
                for alias in nodo.names:
                    yield origen, f"{nodo.module}.{alias.name}".removeprefix("src.")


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


# La raíz de composición (decisión técnica, 23/11/2026) es la única que arma costeo y precios. Nada
# la importa de forma estática: se carga por nombre desde PRECIOS_CONSTRUCTOR
# (infrastructure/fastapi/dependencies/constructor_precios.py), validada al arrancar.
RAIZ_DE_COMPOSICION = "infrastructure.composicion"
# Los contextos que antes formaban el paquete `presupuestador`. Se reconocen por su carpeta.
CONTEXTOS_DE_COSTO = frozenset({*CONTEXTOS_PRESUPUESTADOR, "remuneraciones"})
# La base de costeo: implementa sus puertos, así que conoce ese contexto y ningún otro.
BASE_DE_COSTEO = "infrastructure.mysql"
# Sin controlar en estas dos reglas: que los comandos importen costeo, precios y la composición está
# pendiente del dueño (docs/referencia/arquitectura-ddd.md, sección 6).
COMANDOS = "infrastructure.cli"


def _esta_en(modulo: str, paquete: str) -> bool:
    return modulo == paquete or modulo.startswith(paquete + ".")


def _es_raiz(modulo: str) -> bool:
    return _esta_en(modulo, RAIZ_DE_COMPOSICION)


def _contexto_de_costo(modulo: str) -> str | None:
    """`costeo` para `domain.costeo.x`, `application.costeo.x` o `adapters.costeo.x`."""
    capa, contexto, *_ = [*modulo.split("."), "", ""]
    if capa in SINONIMOS_DE_CAPA and contexto in CONTEXTOS_DE_COSTO:
        return contexto
    return None


def _imports_de_costo_indebidos(src: Path) -> list[str]:
    indebidos: list[str] = []
    for origen, destino in _imports_de(src, [src]):
        contexto = _contexto_de_costo(destino)
        if contexto is None or _es_raiz(origen) or _esta_en(origen, COMANDOS):
            continue
        propio = "costeo" if _esta_en(origen, BASE_DE_COSTEO) else _contexto_de_costo(origen)
        if contexto != propio:
            indebidos.append(f"{origen} importa {destino}")
    return indebidos


def _imports_estaticos_de_la_composicion(src: Path) -> list[str]:
    return [
        f"{origen} importa {destino}"
        for origen, destino in _imports_de(src, [src])
        if _es_raiz(destino) and not _es_raiz(origen) and not _esta_en(origen, COMANDOS)
    ]


def test_cotizaciones_no_importa_estaticamente_ni_composicion_ni_presupuestador() -> None:
    prohibidos = [
        f"{origen} importa {destino}"
        for origen, destino in _imports("cotizaciones")
        if _es_raiz(destino) or _contexto_de_costo(destino) is not None
    ]
    assert prohibidos == []


def test_solo_la_raiz_de_composicion_importa_costeo_y_precios() -> None:
    assert _imports_de_costo_indebidos(SRC) == []


def test_nada_importa_composicion_de_forma_estatica() -> None:
    assert _imports_estaticos_de_la_composicion(SRC) == []


def test_las_reglas_de_composicion_miran_paquetes_que_existen() -> None:
    # Si una carpeta cambia de nombre, las dos reglas de arriba pasarían siempre.
    modulos = list(_imports_de(SRC, [SRC]))
    assert {"costeo", "precios"} <= {_contexto_de_costo(destino) for _, destino in modulos}
    for paquete in (RAIZ_DE_COMPOSICION, BASE_DE_COSTEO, COMANDOS):
        assert any(_esta_en(origen, paquete) for origen, _ in modulos), paquete


def _modulo_con(src: Path, ruta: str, linea: str) -> None:
    archivo = src / ruta
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text(linea + "\n", encoding="utf-8")


@pytest.mark.parametrize(
    ("ruta", "linea"),
    [
        ("infrastructure/plantillas/sitio.py", "from src.domain.costeo import entities"),
        ("infrastructure/plantillas/sitio.py", "from src.domain import costeo"),
        ("infrastructure/plantillas/sitio.py", "import src.adapters.precios.gateways"),
        ("infrastructure/fastapi/app.py", "from src.application.precios.dtos import x"),
        ("infrastructure/mysql/repositories/x.py", "from src.domain.precios.events import x"),
        ("infrastructure/composicion_vieja/x.py", "from src.domain.costeo import entities"),
        ("application/cotizaciones/use_cases/x.py", "from src.domain.remuneraciones import x"),
        ("domain/precios/services.py", "from src.domain.costeo.services import x"),
        ("main.py", "from src.domain.presupuestos.value_objects import x"),
    ],
)
def test_la_regla_detecta_un_import_indebido_de_costo(
    tmp_path: Path, ruta: str, linea: str
) -> None:
    _modulo_con(tmp_path, ruta, linea)
    assert len(_imports_de_costo_indebidos(tmp_path)) == 1


@pytest.mark.parametrize(
    ("ruta", "linea"),
    [
        ("infrastructure/composicion/precios.py", "from src.domain.costeo import entities"),
        ("infrastructure/mysql/repositories/x.py", "from src.domain.costeo.ports import x"),
        ("application/precios/use_cases/x.py", "from src.domain.precios.entities import x"),
        ("infrastructure/plantillas/sitio.py", "from src.domain.cotizaciones import entities"),
    ],
)
def test_la_regla_permite_lo_propio_y_la_composicion(tmp_path: Path, ruta: str, linea: str) -> None:
    _modulo_con(tmp_path, ruta, linea)
    assert _imports_de_costo_indebidos(tmp_path) == []


@pytest.mark.parametrize(
    ("ruta", "linea"),
    [
        (
            "infrastructure/plantillas/sitio.py",
            "from src.infrastructure.composicion import precios",
        ),
        ("infrastructure/fastapi/app.py", "from src.infrastructure import composicion"),
        ("adapters/precios/gateways/x.py", "import src.infrastructure.composicion.precios"),
        ("main.py", "from src.infrastructure.composicion.precios import construir"),
    ],
)
def test_la_regla_detecta_un_import_estatico_de_la_composicion(
    tmp_path: Path, ruta: str, linea: str
) -> None:
    _modulo_con(tmp_path, ruta, linea)
    assert len(_imports_estaticos_de_la_composicion(tmp_path)) == 1
