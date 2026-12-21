# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/plantillas/paginas_internas.py
"""Páginas internas del sitio, declaradas en `data/sitio/pages/<slug>.yaml`.

Activar una página es agregar su YAML con `publicada: true`: no hace falta tocar código. Todos los
YAML se validan aunque no estén publicados, así un error de forma aparece antes de publicar. Solo
se genera (y entra al sitemap) lo publicado.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from markupsafe import Markup
from src.adapters.catalogo.gateways.yaml_catalogo import YamlCatalogoGateway
from src.domain.compartido.value_objects import Catalogo
from src.infrastructure.plantillas.sitio import (
    RAIZ_CONTENIDO,
    RAIZ_PUBLIC,
    Pagina,
    _validar_tarjeta,
)

RAIZ_PAGINAS = RAIZ_CONTENIDO / "pages"
PLANTILLA_INTERNA = "sitio/pages/internal.html.j2"
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_CLAVES_PRESELECCION = ("papel", "manija", "logo")


@dataclass(frozen=True, slots=True)
class PaginaInterna:
    """Una página interna validada. `preguntas` y `preseleccion` son opcionales."""

    slug: str
    publicada: bool
    titulo: str
    descripcion: str
    h1: str
    parrafos: tuple[str, ...]
    preguntas: tuple[dict[str, str], ...] = ()
    preseleccion: Mapping[str, str] | None = field(default=None)
    # Texto del enlace desde la portada. None: la portada no enlaza a esta página.
    en_portada: str | None = None

    @property
    def archivo(self) -> str:
        return f"{self.slug}.html"


def _texto(bloque: Mapping[str, Any], clave: str, ruta: Path) -> str:
    valor = bloque.get(clave)
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"falta {clave} en {ruta}")
    return valor


def _lista_de_textos(valor: Any, ruta: Path, clave: str) -> tuple[str, ...]:
    if not isinstance(valor, list) or not valor:
        raise ValueError(f"{clave} en {ruta} debe ser una lista con al menos un texto")
    for item in valor:
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"{clave} en {ruta} tiene un elemento vacío o que no es texto")
    return tuple(valor)


def _preguntas(valor: Any, ruta: Path) -> tuple[dict[str, str], ...]:
    if valor is None:
        return ()
    if not isinstance(valor, list):
        raise ValueError(f"preguntas en {ruta} debe ser una lista")
    salida = []
    for item in valor:
        if not isinstance(item, dict):
            raise ValueError(f"cada pregunta en {ruta} debe tener pregunta y respuesta")
        salida.append(
            {
                "pregunta": _texto(item, "pregunta", ruta),
                "respuesta": _texto(item, "respuesta", ruta),
            }
        )
    return tuple(salida)


def _preseleccion(valor: Any, ruta: Path, catalogo: Catalogo) -> Mapping[str, str] | None:
    """Lo que el formulario de la página deja elegido: papel, manija y logo, del catálogo."""
    if valor is None:
        return None
    if not isinstance(valor, dict) or any(c not in valor for c in _CLAVES_PRESELECCION):
        raise ValueError(f"preseleccion en {ruta} debe tener papel, manija y logo")
    tarjeta = {c: str(valor[c]) for c in _CLAVES_PRESELECCION}
    try:
        _validar_tarjeta(tarjeta, catalogo)
    except ValueError as error:
        raise ValueError(f"preseleccion en {ruta}: {error}") from error
    return tarjeta


def _en_portada(valor: Any, ruta: Path) -> str | None:
    if valor is None:
        return None
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"en_portada en {ruta} debe ser el texto del enlace")
    return valor


def enlaces_en_portada(paginas: list[PaginaInterna]) -> list[dict[str, str]]:
    """Enlaces de la portada: solo de las páginas publicadas que lo piden en su YAML."""
    return [
        {"href": "/" + p.archivo, "texto": p.en_portada}
        for p in paginas
        if p.publicada and p.en_portada
    ]


def leer_pagina(ruta: Path, catalogo: Catalogo) -> PaginaInterna:
    """Lee y valida un YAML de página. Un error nombra el archivo y el dato."""
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    if not isinstance(datos, dict):
        raise ValueError(f"se esperaba un mapeo YAML en {ruta}")
    slug = _texto(datos, "slug", ruta)
    if slug != ruta.stem or not _SLUG.fullmatch(slug):
        raise ValueError(
            f"slug en {ruta} debe ser {ruta.stem!r} y solo minúsculas, números y guiones"
        )
    publicada = datos.get("publicada", False)
    if not isinstance(publicada, bool):
        raise ValueError(f"publicada en {ruta} debe ser true o false")
    meta = datos.get("meta")
    if not isinstance(meta, dict):
        raise ValueError(f"falta el bloque meta en {ruta}")
    return PaginaInterna(
        slug=slug,
        publicada=publicada,
        titulo=_texto(meta, "title", ruta),
        descripcion=_texto(meta, "description", ruta),
        h1=_texto(datos, "h1", ruta),
        parrafos=_lista_de_textos(datos.get("parrafos"), ruta, "parrafos"),
        preguntas=_preguntas(datos.get("preguntas"), ruta),
        preseleccion=_preseleccion(datos.get("preseleccion"), ruta, catalogo),
        en_portada=_en_portada(datos.get("en_portada"), ruta),
    )


def cargar_paginas(raiz: Path = RAIZ_PAGINAS) -> list[PaginaInterna]:
    """Todas las páginas declaradas (publicadas o no), validadas y con slug único."""
    if not raiz.is_dir():
        return []
    catalogo = YamlCatalogoGateway().cargar()
    return [leer_pagina(ruta, catalogo) for ruta in sorted(raiz.glob("*.yaml"))]


def paginas_publicadas(raiz: Path = RAIZ_PAGINAS) -> list[PaginaInterna]:
    return [p for p in cargar_paginas(raiz) if p.publicada]


def url_de_inicio(raiz_contenido: Path = RAIZ_CONTENIDO) -> str:
    """La URL de la portada (con barra final) sale de home.yaml: no se repite en cada página."""
    home = yaml.safe_load((raiz_contenido / "home.yaml").read_text(encoding="utf-8"))
    url = home["meta"]["url"]
    if not isinstance(url, str) or not url.endswith("/"):
        raise ValueError("meta.url de home.yaml debe terminar en /")
    return url


def _datos_estructurados(pagina: PaginaInterna, url_inicio: str) -> dict[str, Markup]:
    """JSON-LD de la página: migas y servicio, armados con json.dumps (nada a mano)."""
    url = url_inicio + pagina.archivo
    migas = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Inicio", "item": url_inicio},
            {"@type": "ListItem", "position": 2, "name": pagina.h1, "item": url},
        ],
    }
    servicio = {
        "@context": "https://schema.org",
        "@type": "Service",
        "name": pagina.h1,
        "description": pagina.descripcion,
        "url": url,
        "provider": {"@id": url_inicio + "#negocio"},
        "areaServed": {"@type": "Country", "name": "Argentina"},
    }
    return {
        "migas_jsonld": Markup(json.dumps(migas, ensure_ascii=False, separators=(",", ":"))),
        "servicio_jsonld": Markup(json.dumps(servicio, ensure_ascii=False, separators=(",", ":"))),
    }


def pagina_a_pagina(pagina: PaginaInterna, url_inicio: str) -> Pagina:
    """`Pagina` lista para `renderizar_pagina`: meta propia, canónica, migas y servicio."""
    url = url_inicio + pagina.archivo
    datos: dict[str, Any] = {
        "meta": {
            "title": pagina.titulo,
            "description": pagina.descripcion,
            "url": url,
            "og_title": pagina.titulo,
            "og_description": pagina.descripcion,
        },
        "pagina": pagina,
        "preguntas": [dict(p) for p in pagina.preguntas],
        "preseleccion": pagina.preseleccion,
        **_datos_estructurados(pagina, url_inicio),
    }
    return Pagina(PLANTILLA_INTERNA, RAIZ_PUBLIC / pagina.archivo, lambda: datos)
