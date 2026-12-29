# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_foto_principal.py
"""La foto principal en celular (Issue #138): un solo archivo, liviano, y el mismo que se precarga.

Con `srcset` y anchos, un celular de densidad 2,6 o 3 pide la foto de escritorio. Por eso la de
celular va en un <source> con `media`. Si la precarga no coincide, el navegador baja dos fotos.
"""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
IMAGENES = RAIZ / "static" / "img"
CELULAR = 'media="(max-width: 639px)"'
ESCRITORIO = 'media="(min-width: 640px)"'
FOTO_CELULAR = "assets/img/hero-bolsas-768.webp"


def _portada() -> str:
    return (RAIZ / "public" / "index.html").read_text(encoding="utf-8")


def _foto() -> str:
    bloque = re.search(r'<div class="mp-hero__media">(.*?)</div>', _portada(), re.S)
    assert bloque
    return bloque.group(1)


def _precargas() -> list[str]:
    enlaces = re.findall(r'<link rel="preload"[^>]*>', _portada())
    return [e for e in enlaces if "hero-bolsas" in e]


def _atributo(etiqueta: str, nombre: str) -> str:
    valor = re.search(rf'\b{nombre}="([^"]*)"', etiqueta)
    assert valor, f"falta {nombre} en {etiqueta}"
    return valor.group(1)


def test_en_celular_se_pide_un_solo_archivo() -> None:
    fuentes = re.findall(r"<source [^>]*>", _foto())
    assert len(fuentes) == 1
    assert CELULAR in fuentes[0]
    assert _atributo(fuentes[0], "srcset") == FOTO_CELULAR


def test_la_precarga_pide_la_misma_foto_que_la_pagina() -> None:
    celular, escritorio = _precargas()
    assert CELULAR in celular
    assert _atributo(celular, "href") == FOTO_CELULAR
    imagen = re.search(r"<img [^>]*>", _foto())
    assert imagen
    assert ESCRITORIO in escritorio
    assert _atributo(escritorio, "imagesrcset") == _atributo(imagen.group(), "srcset")
    assert _atributo(escritorio, "imagesizes") == _atributo(imagen.group(), "sizes")


def test_la_foto_de_celular_pesa_menos_que_la_de_escritorio() -> None:
    celular = (IMAGENES / "hero-bolsas-768.webp").stat().st_size
    escritorio = (IMAGENES / "hero-bolsas-1024.webp").stat().st_size
    assert celular < escritorio * 0.7
