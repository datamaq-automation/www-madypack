# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_paginas_internas.py
"""Páginas internas: se generan solo si están publicadas, con su canónica y datos estructurados."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from src.infrastructure.cli import generar_sitio
from src.infrastructure.plantillas import paginas_internas as pi
from src.infrastructure.plantillas import sitio
from src.infrastructure.settings.config import RAIZ_REPO

RAIZ_JS = RAIZ_REPO / "static" / "js"
URL_INICIO = "https://madypack.com.ar/"


def _pagina(publicada: Any, **extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "slug": "bolsas-de-prueba",
        "publicada": publicada,
        "meta": {"title": "Bolsas de prueba", "description": "Descripción de prueba."},
        "h1": "Encabezado de prueba",
        "parrafos": ["Párrafo de prueba."],
    }
    base.update(extra)
    return base


def _escribir(carpeta: Path, datos: dict[str, Any]) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"{datos['slug']}.yaml"
    ruta.write_text(yaml.safe_dump(datos, allow_unicode=True), encoding="utf-8")
    return ruta


def _renderizar(carpeta: Path, slug: str) -> str:
    pagina = next(p for p in pi.paginas_publicadas(carpeta) if p.slug == slug)
    return sitio.renderizar_pagina(pi.pagina_a_pagina(pagina, URL_INICIO))


def _jsonld(html: str) -> list[dict[str, Any]]:
    bloques = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    return [json.loads(b) for b in bloques]


def test_una_pagina_no_publicada_no_se_genera(tmp_path: Path) -> None:
    carpeta = tmp_path / "pages"
    _escribir(carpeta, _pagina(publicada=False))
    assert [p.slug for p in pi.cargar_paginas(carpeta)] == ["bolsas-de-prueba"]
    assert pi.paginas_publicadas(carpeta) == []


def test_una_pagina_publicada_sale_con_su_canonica(tmp_path: Path) -> None:
    carpeta = tmp_path / "pages"
    _escribir(carpeta, _pagina(publicada=True))
    html = _renderizar(carpeta, "bolsas-de-prueba")
    assert '<link rel="canonical" href="https://madypack.com.ar/bolsas-de-prueba.html">' in html
    assert 'property="og:url" content="https://madypack.com.ar/bolsas-de-prueba.html"' in html
    assert "<title>Bolsas de prueba</title>" in html


def test_la_pagina_publicada_tiene_migas_y_servicio_validos(tmp_path: Path) -> None:
    carpeta = tmp_path / "pages"
    _escribir(carpeta, _pagina(publicada=True))
    tipos = {d["@type"]: d for d in _jsonld(_renderizar(carpeta, "bolsas-de-prueba"))}
    migas = tipos["BreadcrumbList"]["itemListElement"]
    assert [m["position"] for m in migas] == [1, 2]
    assert migas[1]["item"] == "https://madypack.com.ar/bolsas-de-prueba.html"
    servicio = tipos["Service"]
    assert servicio["name"] == "Encabezado de prueba"
    assert servicio["provider"] == {"@id": "https://madypack.com.ar/#negocio"}


def test_sin_preguntas_no_hay_faqpage_vacio(tmp_path: Path) -> None:
    carpeta = tmp_path / "pages"
    _escribir(carpeta, _pagina(publicada=True))
    tipos = [d["@type"] for d in _jsonld(_renderizar(carpeta, "bolsas-de-prueba"))]
    assert "FAQPage" not in tipos


def test_con_preguntas_hay_faqpage_y_seccion(tmp_path: Path) -> None:
    carpeta = tmp_path / "pages"
    preguntas = [{"pregunta": "¿Pregunta de prueba?", "respuesta": "Respuesta de prueba."}]
    _escribir(carpeta, _pagina(publicada=True, preguntas=preguntas))
    html = _renderizar(carpeta, "bolsas-de-prueba")
    faq = next(d for d in _jsonld(html) if d["@type"] == "FAQPage")
    assert faq["mainEntity"][0]["name"] == "¿Pregunta de prueba?"
    assert 'id="preguntas"' in html


def test_la_preseleccion_llega_al_formulario_y_debe_estar_en_el_catalogo(tmp_path: Path) -> None:
    carpeta = tmp_path / "pages"
    ok = {"papel": "Kraft marrón", "manija": "Con manija", "logo": "Sin logo"}
    _escribir(carpeta, _pagina(publicada=True, preseleccion=ok))
    assert pi.paginas_publicadas(carpeta)[0].preseleccion == ok
    _escribir(carpeta, _pagina(publicada=True, preseleccion={**ok, "papel": "Cartón"}))
    with pytest.raises(ValueError, match="fuera de catálogo"):
        pi.cargar_paginas(carpeta)


def test_el_slug_debe_coincidir_con_el_nombre_del_archivo(tmp_path: Path) -> None:
    carpeta = tmp_path / "pages"
    carpeta.mkdir()
    (carpeta / "otro.yaml").write_text(yaml.safe_dump(_pagina(publicada=True)), encoding="utf-8")
    with pytest.raises(ValueError, match="slug"):
        pi.cargar_paginas(carpeta)


@pytest.mark.parametrize("campo", ["h1", "parrafos"])
def test_falta_un_dato_obligatorio_y_falla_con_el_archivo(tmp_path: Path, campo: str) -> None:
    carpeta = tmp_path / "pages"
    datos = _pagina(publicada=True)
    del datos[campo]
    _escribir(carpeta, datos)
    with pytest.raises(ValueError, match=campo):
        pi.cargar_paginas(carpeta)


def test_publicada_debe_ser_booleano(tmp_path: Path) -> None:
    carpeta = tmp_path / "pages"
    _escribir(carpeta, _pagina(publicada="sí"))
    with pytest.raises(ValueError, match="publicada"):
        pi.cargar_paginas(carpeta)


def test_el_ejemplo_del_repo_no_esta_publicado() -> None:
    ejemplo = next(p for p in pi.cargar_paginas() if p.slug == "ejemplo")
    assert ejemplo.slug == "ejemplo" and ejemplo.publicada is False


def test_con_paginas_no_publicadas_la_portada_no_cambia() -> None:
    """Sin páginas publicadas, las páginas a generar son exactamente las fijas."""
    assert [p.salida for p in generar_sitio.paginas_a_generar()] == [
        p.salida for p in sitio.PAGINAS
    ]
    assert generar_sitio.verificar_todas() == []


def test_la_preseleccion_marca_la_opcion_solo_en_la_primera_linea(tmp_path: Path) -> None:
    carpeta = tmp_path / "pages"
    pre = {"papel": "Kraft blanco", "manija": "Sin manija", "logo": "Con logo"}
    _escribir(carpeta, _pagina(publicada=True, preseleccion=pre))
    html = _renderizar(carpeta, "bolsas-de-prueba")
    assert '<option value="Kraft blanco" selected>' in html
    assert '<option value="Sin manija" selected>' in html
    assert '<option value="Con logo" selected>' in html
    assert html.count(" selected>") == 3 + html.count('<option value="" selected>')


def test_sin_preseleccion_no_hay_opciones_marcadas(tmp_path: Path) -> None:
    carpeta = tmp_path / "pages"
    _escribir(carpeta, _pagina(publicada=True))
    html = _renderizar(carpeta, "bolsas-de-prueba")
    assert html.count('value="Kraft blanco" selected') == 0
    assert html.count('<option value="" selected>') == 4


def test_el_pedido_lleva_page_location_en_la_lista_blanca_de_gtm() -> None:
    valor = (RAIZ_JS / "medicion" / "valor.js").read_text(encoding="utf-8")
    envio = (RAIZ_JS / "cotizacion" / "envio.js").read_text(encoding="utf-8")
    assert "'page_location'" in valor
    assert "page_location: location.origin + location.pathname" in envio


def test_el_enlace_a_la_portada_solo_sale_si_la_pagina_esta_publicada_y_lo_pide(
    tmp_path: Path,
) -> None:
    carpeta = tmp_path / "pages"
    _escribir(carpeta, _pagina(publicada=False, en_portada="Bolsas de prueba"))
    assert pi.enlaces_en_portada(pi.cargar_paginas(carpeta)) == []
    _escribir(carpeta, _pagina(publicada=True, en_portada="Bolsas de prueba"))
    enlaces = pi.enlaces_en_portada(pi.cargar_paginas(carpeta))
    assert enlaces == [{"href": "/bolsas-de-prueba.html", "texto": "Bolsas de prueba"}]


def test_sin_en_portada_la_pagina_no_enlaza_desde_la_portada(tmp_path: Path) -> None:
    carpeta = tmp_path / "pages"
    _escribir(carpeta, _pagina(publicada=True))
    assert pi.enlaces_en_portada(pi.cargar_paginas(carpeta)) == []


def test_en_portada_vacio_falla_con_el_archivo(tmp_path: Path) -> None:
    carpeta = tmp_path / "pages"
    _escribir(carpeta, _pagina(publicada=True, en_portada="  "))
    with pytest.raises(ValueError, match="en_portada"):
        pi.cargar_paginas(carpeta)


def test_la_portada_con_enlaces_muestra_la_seccion_y_sin_enlaces_no() -> None:
    enlaces = [{"href": "/bolsas-de-prueba.html", "texto": "Bolsas de prueba"}]
    con = sitio.renderizar_pagina(generar_sitio._portada_con_enlaces(sitio.PAGINAS[0], enlaces))
    assert 'href="/bolsas-de-prueba.html">Bolsas de prueba</a>' in con
    assert "mp-page-links" in con
    sin = sitio.renderizar_pagina(sitio.PAGINAS[0])
    assert "mp-page-links" not in sin


def test_el_css_de_los_enlaces_usa_solo_tokens_existentes() -> None:
    """La sección de enlaces no tiene colores propios: solo variables que ya están en tokens.css."""
    css = (RAIZ_JS.parent / "css" / "inicio.css").read_text(encoding="utf-8") + (
        RAIZ_JS.parent / "css" / "componentes.css"
    ).read_text(encoding="utf-8")
    tokens = (RAIZ_JS.parent / "css" / "tokens.css").read_text(encoding="utf-8")
    bloques = re.findall(r"\.mp-page-(?:links|intro)[^{]*\{[^}]*\}", css)
    assert len(bloques) >= 5
    definidas = set(re.findall(r"(--[\w-]+):", tokens))
    for bloque in bloques:
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgb\(|hsl\(", bloque), bloque
        for usada in re.findall(r"var\((--[\w-]+)\)", bloque):
            assert usada in definidas, usada
