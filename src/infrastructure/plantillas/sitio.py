# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/plantillas/sitio.py
"""Definición de páginas estáticas del sitio y archivos mantenidos a mano en `public/`."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

import yaml
from markupsafe import Markup
from src.adapters.catalogo.gateways.yaml_catalogo import YamlCatalogoGateway
from src.domain.compartido.value_objects import Catalogo
from src.infrastructure.plantillas.entorno import RAIZ_PLANTILLAS, renderizar
from src.infrastructure.settings.config import RAIZ_REPO

RAIZ_CONTENIDO = RAIZ_REPO / "data" / "sitio"
RAIZ_PUBLIC = RAIZ_REPO / "public"
RAIZ_JS = RAIZ_REPO / "static" / "js"


@dataclass(frozen=True, slots=True)
class Pagina:
    """Una página estática generada desde `templates/` hacia `public/`."""

    plantilla: str
    salida: Path
    cargar_datos: Callable[[], dict[str, Any]]


def miles(numero: int) -> str:
    """Un entero con punto de miles, como se escribe en el sitio: 1000 -> «1.000»."""
    return f"{numero:,}".replace(",", ".")


def limites_json(catalogo: Catalogo) -> Markup:
    """Los límites del pedido que usa el JavaScript del formulario."""
    limites = {"cantidad_minima": catalogo.cantidad_minima, "max_bolsas": catalogo.max_bolsas}
    return Markup(json.dumps(limites, separators=(",", ":")))


def _validar_tarjeta(tarjeta: Mapping[str, Any], catalogo: Catalogo) -> None:
    """Una tarjeta completa el formulario: sus datos tienen que ser opciones del catálogo."""
    for campo, opciones in (
        ("papel", catalogo.papeles),
        ("manija", catalogo.manijas),
        ("logo", ("", *catalogo.logos)),
    ):
        if tarjeta[campo] not in opciones:
            raise ValueError(f"tarjeta con {campo} fuera de catálogo: {tarjeta[campo]!r}")


CAMPOS_META_PORTADA: tuple[str, ...] = ("title", "description", "url", "og_title", "og_description")
CAMPOS_MAYORISTA: tuple[str, ...] = ("title", "paragraph")


def _leer_home(ruta: Path) -> dict[str, Any]:
    """Lee `home.yaml`: los textos de <head> de la portada y la sección opcional de mayoristas."""
    if not ruta.is_file():
        raise ValueError(f"falta {ruta}: ahí están el título y la descripción de la portada")
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    if not isinstance(datos, dict):
        raise ValueError(f"Se esperaba un mapeo YAML en {ruta}")
    return datos


def _faltantes(bloque: Any, campos: tuple[str, ...]) -> list[str]:
    if not isinstance(bloque, dict):
        return list(campos)
    return [c for c in campos if not isinstance(bloque.get(c), str) or not bloque[c].strip()]


def _meta_portada(home: Mapping[str, Any], ruta: Path, minimo: str) -> dict[str, str]:
    """Textos de <head> de la portada. Un dato obligatorio ausente falla con su nombre."""
    meta = home.get("meta")
    faltan = _faltantes(meta, CAMPOS_META_PORTADA)
    if faltan:
        raise ValueError(f"faltan en {ruta} (bloque meta): {', '.join(faltan)}")
    assert isinstance(meta, dict)
    resultado = {campo: meta[campo] for campo in CAMPOS_META_PORTADA}
    try:
        resultado["description"] = meta["description"].format(cantidad_minima=minimo)
    except (KeyError, IndexError) as error:
        raise ValueError(f"marcador desconocido en {ruta} (meta.description): {error}") from error
    return resultado


def _mayorista(home: Mapping[str, Any], ruta: Path) -> dict[str, str] | None:
    """Sección opcional: si el bloque no está, no se genera nada."""
    bloque = home.get("wholesale")
    if bloque is None:
        return None
    faltan = _faltantes(bloque, CAMPOS_MAYORISTA)
    if faltan:
        raise ValueError(f"faltan en {ruta} (bloque wholesale): {', '.join(faltan)}")
    return {campo: bloque[campo] for campo in CAMPOS_MAYORISTA}


def cargar_datos_inicio(raiz_contenido: Path = RAIZ_CONTENIDO) -> dict[str, Any]:
    """Carga los YAML de la portada: tarjetas y preguntas, y `home.yaml` (textos de <head>)."""
    datos: dict[str, Any] = {}
    for nombre in ("catalog-cards.yaml", "faq.yaml"):
        ruta = raiz_contenido / nombre
        if ruta.is_file():
            cargado = yaml.safe_load(ruta.read_text(encoding="utf-8"))
            if isinstance(cargado, dict):
                datos.update(cargado)
    catalogo = YamlCatalogoGateway().cargar()
    for tarjeta in datos.get("tarjetas", []):
        _validar_tarjeta(tarjeta, catalogo)
    minimo = miles(catalogo.cantidad_minima)
    for pregunta in datos.get("preguntas", []):
        pregunta["respuesta"] = pregunta["respuesta"].format(cantidad_minima=minimo)
    ruta_home = raiz_contenido / "home.yaml"
    home = _leer_home(ruta_home)
    datos["meta"] = _meta_portada(home, ruta_home, minimo)
    datos["wholesale"] = _mayorista(home, ruta_home)
    return datos


def cargar_datos_politica(raiz_contenido: Path = RAIZ_CONTENIDO) -> dict[str, Any]:
    """Lee el YAML de la política de privacidad y valida su estructura raíz."""
    ruta_yaml = raiz_contenido / "privacy-policy.yaml"
    datos = yaml.safe_load(ruta_yaml.read_text(encoding="utf-8"))
    if not isinstance(datos, dict):
        raise ValueError(f"Se esperaba un mapeo YAML en {ruta_yaml}")
    return datos


def mapa_de_modulos_js(raiz_js: Path = RAIZ_JS) -> Markup:
    """Import map con TODOS los módulos de static/js/, cada uno con ?v=__VERSION__."""
    imports: dict[str, str] = {}
    for ruta in sorted(raiz_js.rglob("*.js")):
        url = "/assets/js/" + ruta.relative_to(raiz_js).as_posix()
        imports[url] = url + "?v=__VERSION__"
    return Markup(
        '{"imports":'
        + json.dumps(imports, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "}"
    )


PAGINAS: tuple[Pagina, ...] = (
    Pagina("sitio/pages/home.html.j2", RAIZ_PUBLIC / "index.html", cargar_datos_inicio),
    Pagina(
        "sitio/pages/privacy-policy.html.j2",
        RAIZ_PUBLIC / "politica-de-privacidad.html",
        cargar_datos_politica,
    ),
)

ARCHIVOS_A_MANO: frozenset[str] = frozenset(
    {
        "404.html",
        "apple-touch-icon.png",
        "favicon-32.png",
        "favicon.ico",
        "google1a6f840dc439314e.html",
        ".htaccess",
        "icon-192.png",
        "icon-512.png",
        "robots.txt",
        "sitemap.xml",
        "site.webmanifest",
    }
)


def globales_del_sitio() -> dict[str, Any]:
    """Lo que toda plantilla del sitio puede usar sin recibirlo en su contexto."""
    catalogo = YamlCatalogoGateway().cargar()
    return {
        "catalogo": catalogo,
        "limites_json": partial(limites_json, catalogo),
        "mapa_modulos_js": mapa_de_modulos_js,
        "miles": miles,
    }


def renderizar_pagina(
    pagina: Pagina,
    *,
    datos: Mapping[str, Any] | None = None,
    raiz_plantillas: Path = RAIZ_PLANTILLAS,
) -> str:
    """Renderiza una `Pagina` completa con `StrictUndefined` y `plantilla_origen`."""
    contexto: dict[str, Any] = dict(datos if datos is not None else pagina.cargar_datos())
    contexto.setdefault("plantilla_origen", pagina.plantilla)
    return renderizar(
        pagina.plantilla,
        contexto,
        raiz_plantillas=raiz_plantillas,
        globales=globales_del_sitio(),
        politicas={"json.dumps_kwargs": {"ensure_ascii": False}},
    )
