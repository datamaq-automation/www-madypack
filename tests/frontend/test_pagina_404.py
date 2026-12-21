# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_pagina_404.py
"""public/404.html: página de error propia, para el ErrorDocument (lo planifica DevOps)."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from src.domain.cotizaciones.value_objects import RUTAS_PUBLICAS
from src.infrastructure.cli.indexacion import generar
from src.infrastructure.settings.config import RAIZ_REPO

PAGINA = RAIZ_REPO / "public" / "404.html"


def _html() -> str:
    return PAGINA.read_text(encoding="utf-8")


def test_es_utf8_y_declara_el_charset() -> None:
    assert '<meta charset="utf-8">' in _html()


def test_siempre_noindex_y_sin_canonical() -> None:
    html = _html()
    assert '<meta name="robots" content="noindex, nofollow">' in html
    assert 'rel="canonical"' not in html


def test_rutas_absolutas_porque_se_sirve_desde_cualquier_url() -> None:
    refs = re.findall(r'(?:href|src)="([^"#]*)', _html())
    relativas = [r for r in refs if r and not r.startswith(("/", "http"))]
    assert not relativas, relativas


def test_enlaces_internos_apuntan_a_archivos_que_existen() -> None:
    for ruta in re.findall(r'(?:href|src)="(/[^"?#]*)', _html()):
        archivo = "index.html" if ruta == "/" else ruta.lstrip("/")
        destino = (
            RAIZ_REPO / "static" / archivo.removeprefix("assets/")
            if archivo.startswith("assets/")
            else RAIZ_REPO / "public" / archivo
        )
        assert destino.is_file(), ruta


def test_no_esta_en_el_sitemap() -> None:
    assert "/404.html" not in RUTAS_PUBLICAS


def test_con_indexable_true_la_pagina_sigue_noindex(tmp_path: Path) -> None:
    copia = tmp_path / "public"
    shutil.copytree(RAIZ_REPO / "public", copia)
    generar(copia, indexable=True)
    assert "noindex, nofollow" in (copia / "404.html").read_text(encoding="utf-8")
