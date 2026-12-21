# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_paginas_internas_sitemap.py
"""El sitemap suma las páginas internas publicadas, con su canónica, y no cambia sin ellas."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
import yaml
from src.domain.cotizaciones.events import sitemap_xml
from src.domain.cotizaciones.value_objects import RUTAS_PUBLICAS
from src.infrastructure.cli import generar_sitio
from src.infrastructure.cli.indexacion import generar, rutas_internas
from src.infrastructure.plantillas import paginas_internas as pi
from src.infrastructure.plantillas import sitio
from src.infrastructure.settings.config import RAIZ_REPO

URL = "https://madypack.com.ar/bolsas-de-prueba.html"


@pytest.fixture
def frontend(tmp_path: Path) -> Path:
    copia = tmp_path / "public"
    shutil.copytree(RAIZ_REPO / "public", copia)
    return copia


def _publicar(frontend: Path, tmp_path: Path, publicada: bool) -> None:
    carpeta = tmp_path / "pages"
    carpeta.mkdir()
    datos = {
        "slug": "bolsas-de-prueba",
        "publicada": publicada,
        "meta": {"title": "Bolsas de prueba", "description": "Descripción de prueba."},
        "h1": "Encabezado de prueba",
        "parrafos": ["Párrafo de prueba."],
    }
    (carpeta / "bolsas-de-prueba.yaml").write_text(yaml.safe_dump(datos), encoding="utf-8")
    if publicada:
        pagina = pi.paginas_publicadas(carpeta)[0]
        html = sitio.renderizar_pagina(pi.pagina_a_pagina(pagina, pi.url_de_inicio()))
        (frontend / pagina.archivo).write_text(html, encoding="utf-8")


def test_sin_paginas_publicadas_el_sitemap_es_el_de_siempre(frontend: Path) -> None:
    generar(frontend, indexable=True)
    assert rutas_internas(frontend) == ()
    assert (frontend / "sitemap.xml").read_text(encoding="utf-8") == sitemap_xml(None)


def test_una_pagina_publicada_sale_en_el_sitemap_con_su_canonica(
    frontend: Path, tmp_path: Path
) -> None:
    _publicar(frontend, tmp_path, publicada=True)
    generar(frontend, indexable=True)
    sitemap = (frontend / "sitemap.xml").read_text(encoding="utf-8")
    assert f"<loc>{URL}</loc>" in sitemap
    html = (frontend / "bolsas-de-prueba.html").read_text(encoding="utf-8")
    assert f'<link rel="canonical" href="{URL}">' in html
    for ruta in RUTAS_PUBLICAS:
        assert f"<loc>https://madypack.com.ar{ruta}</loc>" in sitemap


def test_una_pagina_no_publicada_no_sale_en_el_sitemap(frontend: Path, tmp_path: Path) -> None:
    _publicar(frontend, tmp_path, publicada=False)
    generar(frontend, indexable=True)
    assert "bolsas-de-prueba" not in (frontend / "sitemap.xml").read_text(encoding="utf-8")


def test_la_portada_no_cambia_con_paginas_internas_publicadas(
    frontend: Path, tmp_path: Path
) -> None:
    antes = (frontend / "index.html").read_text(encoding="utf-8")
    _publicar(frontend, tmp_path, publicada=True)
    generar(frontend, indexable=True)
    despues = (frontend / "index.html").read_text(encoding="utf-8")
    assert re.sub(r'<meta name="robots"[^>]*>', "", antes) == re.sub(
        r'<meta name="robots"[^>]*>', "", despues
    )


def test_sin_paginas_internas_no_se_retira_ningun_archivo() -> None:
    assert generar_sitio.archivos_retirados() == []
