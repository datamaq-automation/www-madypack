# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/adapters/test_imagen_flexo.py
"""Pruebas unitarias del adaptador en memoria para raster, SVG y PDF."""

from __future__ import annotations

import io

import pypdfium2  # type: ignore[import-untyped]
import pytest
from PIL import Image
from src.adapters.asistente.gateways.imagen_flexo import (
    ImagenInvalidaError,
    codificar_png,
    decodificar_a_imagen_rgba,
)


def _png_bytes(ancho: int = 24, alto: int = 24) -> bytes:
    img = Image.new("RGBA", (ancho, alto), (20, 40, 180, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _pdf_minimo_bytes() -> bytes:
    doc = pypdfium2.PdfDocument.new()
    doc.new_page(40, 40)
    buf = io.BytesIO()
    doc.save(buf)
    doc.close()
    return buf.getvalue()


def test_decodifica_raster_y_codifica_png() -> None:
    rgba = decodificar_a_imagen_rgba(_png_bytes(400, 400), max_lado=100)
    assert rgba.ancho == 100 and rgba.alto == 100
    salida = codificar_png(rgba)
    assert salida.startswith(b"\x89PNG\r\n\x1a\n")


def test_decodifica_svg_y_rechaza_svg_inseguro() -> None:
    svg_ok = (
        b'<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32">'
        b'<rect width="32" height="32" fill="#112233"/></svg>'
    )
    rgba = decodificar_a_imagen_rgba(svg_ok, max_lado=64)
    assert rgba.ancho == 32 and rgba.alto == 32

    svg_xss = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    with pytest.raises(ImagenInvalidaError, match="no permitidos"):
        decodificar_a_imagen_rgba(svg_xss)


def test_decodifica_pdf_en_memoria() -> None:
    rgba = decodificar_a_imagen_rgba(_pdf_minimo_bytes(), max_lado=80)
    assert rgba.ancho > 0 and rgba.alto > 0


def test_rechaza_archivo_vacio_grande_o_corrupto() -> None:
    with pytest.raises(ImagenInvalidaError):
        decodificar_a_imagen_rgba(b"")
    with pytest.raises(ImagenInvalidaError):
        decodificar_a_imagen_rgba(b"x" * 100, max_bytes=10)
    with pytest.raises(ImagenInvalidaError):
        decodificar_a_imagen_rgba(b"esto no es una imagen")
