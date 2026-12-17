# SPDX-License-Identifier: AGPL-3.0-or-later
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

from adapters.catalogo.gateways.yaml_catalogo import YamlCatalogoGateway
from domain.catalogo.value_objects import Catalogo
from infrastructure.plantillas.entorno import RAIZ_PLANTILLAS, renderizar
from infrastructure.settings.config import RAIZ_REPO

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


def cargar_datos_inicio(raiz_contenido: Path = RAIZ_CONTENIDO) -> dict[str, Any]:
    """Carga los YAML de contenido de la portada (`catalogo.yaml` y `preguntas.yaml`)."""
    datos: dict[str, Any] = {}
    for nombre in ("catalogo.yaml", "preguntas.yaml"):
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
    return datos


def cargar_datos_politica(raiz_contenido: Path = RAIZ_CONTENIDO) -> dict[str, Any]:
    """Lee el YAML de la política de privacidad y valida su estructura raíz."""
    ruta_yaml = raiz_contenido / "politica-de-privacidad.yaml"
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
    Pagina("sitio/pages/inicio.html.j2", RAIZ_PUBLIC / "index.html", cargar_datos_inicio),
    Pagina(
        "sitio/pages/politica-de-privacidad.html.j2",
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
