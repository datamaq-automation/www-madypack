# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_portada_yaml.py
"""Textos de <head> y sección opcional de mayoristas, desde data/sitio/home.yaml.

Se trabaja sobre una copia de data/sitio/ en una carpeta temporal: el repo real no se toca.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml
from src.infrastructure.plantillas import sitio
from src.infrastructure.settings.config import RAIZ_REPO

DATOS_REALES = RAIZ_REPO / "data" / "sitio"


def _copia_de_datos(tmp_path: Path) -> Path:
    destino = tmp_path / "site"
    shutil.copytree(DATOS_REALES, destino)
    return destino


def _home(carpeta: Path) -> dict[str, Any]:
    datos: dict[str, Any] = yaml.safe_load((carpeta / "home.yaml").read_text(encoding="utf-8"))
    return datos


def _guardar_home(carpeta: Path, datos: dict[str, Any]) -> None:
    (carpeta / "home.yaml").write_text(yaml.safe_dump(datos, allow_unicode=True), encoding="utf-8")


def _renderizar_portada(carpeta: Path) -> str:
    datos = sitio.cargar_datos_inicio(carpeta)
    return sitio.renderizar_pagina(sitio.PAGINAS[0], datos=datos)


def test_el_minimo_del_titulo_sale_del_catalogo_y_no_del_yaml() -> None:
    meta = sitio.cargar_datos_inicio(DATOS_REALES)["meta"]
    assert "Pedido mínimo 1.000 unidades" in meta["description"]
    assert "{cantidad_minima}" not in meta["description"]


def test_cada_dato_de_meta_viene_de_home_yaml(tmp_path: Path) -> None:
    carpeta = _copia_de_datos(tmp_path)
    datos = _home(carpeta)
    datos["meta"]["og_title"] = "Otro título para redes"
    _guardar_home(carpeta, datos)
    html = _renderizar_portada(carpeta)
    assert '<meta property="og:title" content="Otro título para redes">' in html


@pytest.mark.parametrize("campo", ["title", "description", "url", "og_title", "og_description"])
def test_falta_un_campo_obligatorio_y_falla_con_su_nombre(tmp_path: Path, campo: str) -> None:
    carpeta = _copia_de_datos(tmp_path)
    datos = _home(carpeta)
    del datos["meta"][campo]
    _guardar_home(carpeta, datos)
    with pytest.raises(ValueError, match=campo):
        sitio.cargar_datos_inicio(carpeta)


def test_falta_home_yaml_y_falla_con_un_mensaje_claro(tmp_path: Path) -> None:
    carpeta = _copia_de_datos(tmp_path)
    (carpeta / "home.yaml").unlink()
    with pytest.raises(ValueError, match=r"home\.yaml"):
        sitio.cargar_datos_inicio(carpeta)


def test_un_marcador_desconocido_falla_con_mensaje_claro(tmp_path: Path) -> None:
    carpeta = _copia_de_datos(tmp_path)
    datos = _home(carpeta)
    datos["meta"]["description"] = "Pedido mínimo {minimo} unidades."
    _guardar_home(carpeta, datos)
    with pytest.raises(ValueError, match="marcador desconocido"):
        sitio.cargar_datos_inicio(carpeta)


def test_sin_bloque_wholesale_no_se_genera_la_seccion(tmp_path: Path) -> None:
    carpeta = _copia_de_datos(tmp_path)
    assert sitio.cargar_datos_inicio(carpeta)["wholesale"] is None
    assert 'id="mayorista"' not in _renderizar_portada(carpeta)


def test_con_bloque_wholesale_se_genera_la_seccion_con_sus_datos(tmp_path: Path) -> None:
    carpeta = _copia_de_datos(tmp_path)
    datos = _home(carpeta)
    datos["wholesale"] = {"title": "Título de prueba", "paragraph": "Párrafo de prueba."}
    _guardar_home(carpeta, datos)
    html = _renderizar_portada(carpeta)
    assert 'id="mayorista"' in html
    assert "Título de prueba" in html and "Párrafo de prueba." in html


def test_wholesale_incompleto_falla_con_su_nombre(tmp_path: Path) -> None:
    carpeta = _copia_de_datos(tmp_path)
    datos = _home(carpeta)
    datos["wholesale"] = {"title": "Solo título"}
    _guardar_home(carpeta, datos)
    with pytest.raises(ValueError, match="paragraph"):
        sitio.cargar_datos_inicio(carpeta)


def test_la_base_no_tiene_textos_de_head_fijos() -> None:
    base = (RAIZ_REPO / "templates" / "sitio" / "base.html.j2").read_text(encoding="utf-8")
    assert "<title>{{ meta.title }}</title>" in base
    assert '<link rel="canonical" href="{{ meta.url }}">' in base
    assert "Bolsas de papel kraft a precio de fábrica" not in base


def test_la_seccion_de_mayoristas_tiene_diseno_propio(tmp_path: Path) -> None:
    carpeta = _copia_de_datos(tmp_path)
    datos = _home(carpeta)
    datos["wholesale"] = {"title": "Título de prueba", "paragraph": "Párrafo de prueba."}
    _guardar_home(carpeta, datos)
    html = _renderizar_portada(carpeta)
    assert (
        'class="mp-wholesale"' in html and 'class="mp-container"' in html.split('id="mayorista"')[1]
    )
    css = (RAIZ_REPO / "static" / "css" / "inicio.css").read_text(encoding="utf-8") + (
        RAIZ_REPO / "static" / "css" / "componentes.css"
    ).read_text(encoding="utf-8")
    assert ".mp-wholesale {" in css and ".mp-wholesale__head" in css
