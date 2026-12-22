# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/asistente/gateways/imagen_flexo.py
"""Adaptador en memoria para decodificar raster/SVG/PDF y codificar vista previa PNG."""

from __future__ import annotations

import io
import re
from typing import Final

import pypdfium2  # type: ignore[import-untyped]
import resvg_py
from PIL import Image, UnidentifiedImageError
from src.domain.asistente.services.imagenes import ImagenRGBA

Image.MAX_IMAGE_PIXELS = 16_000_000

MAX_BYTES_ENTRADA: Final = 5 * 1024 * 1024
MAX_DIMENSION: Final = 360

_PATRON_SVG_INSEGURO: Final = re.compile(
    r"<!(?:entity|doctype)|<script\b|\bon[a-z]+\s*=|javascript:"
    r"|(?:xlink:)?href\s*=\s*[\"']\s*https?://|url\(\s*[\"']?\s*https?://",
    re.IGNORECASE,
)


class ImagenInvalidaError(ValueError):
    """Error al validar o decodificar un archivo de imagen subido."""


def _es_pdf(datos: bytes) -> bool:
    return datos.lstrip().startswith(b"%PDF-")


def _es_svg(datos: bytes) -> bool:
    inicio = datos.lstrip()[:512].lower()
    return b"<svg" in inicio


def _decodificar_pdf(datos: bytes) -> Image.Image:
    doc = pypdfium2.PdfDocument(datos)
    try:
        if len(doc) == 0:
            raise ImagenInvalidaError("El PDF no tiene páginas")
        pagina = doc[0]
        bitmap = pagina.render(scale=2.0)
        pil_img: Image.Image = bitmap.to_pil().convert("RGBA")
        return pil_img
    except ImagenInvalidaError:
        raise
    except Exception as exc:
        raise ImagenInvalidaError("No se pudo renderizar el PDF") from exc
    finally:
        doc.close()


def _decodificar_svg(datos: bytes) -> Image.Image:
    try:
        texto = datos.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ImagenInvalidaError("SVG con codificación inválida") from exc
    if _PATRON_SVG_INSEGURO.search(texto):
        raise ImagenInvalidaError("El SVG contiene elementos no permitidos")
    try:
        png_bytes = resvg_py.svg_to_bytes(svg_string=texto)
        with Image.open(io.BytesIO(png_bytes)) as img:
            return img.convert("RGBA")
    except Exception as exc:
        raise ImagenInvalidaError("No se pudo renderizar el SVG") from exc


def _decodificar_raster(datos: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(datos)) as img:
            return img.convert("RGBA")
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise ImagenInvalidaError("Formato de imagen no soportado o dañado") from exc


def decodificar_a_imagen_rgba(
    datos: bytes, *, max_bytes: int = MAX_BYTES_ENTRADA, max_lado: int = MAX_DIMENSION
) -> ImagenRGBA:
    """Decodifica raster, SVG o PDF en memoria a `ImagenRGBA` acotada."""
    if not datos or len(datos) > max_bytes:
        raise ImagenInvalidaError("Archivo vacío o excede el tamaño máximo permitido")
    if _es_pdf(datos):
        img = _decodificar_pdf(datos)
    elif _es_svg(datos):
        img = _decodificar_svg(datos)
    else:
        img = _decodificar_raster(datos)
    img.thumbnail((max_lado, max_lado), Image.Resampling.LANCZOS)
    ancho, alto = img.size
    raw = img.tobytes()
    pixeles = tuple((raw[i], raw[i + 1], raw[i + 2], raw[i + 3]) for i in range(0, len(raw), 4))
    return ImagenRGBA(ancho=ancho, alto=alto, pixeles=pixeles)


def codificar_png(imagen: ImagenRGBA) -> bytes:
    """Codifica una `ImagenRGBA` a bytes PNG en memoria."""
    crudo = bytes(c for px in imagen.pixeles for c in px)
    img = Image.frombytes("RGBA", (imagen.ancho, imagen.alto), crudo)
    salida = io.BytesIO()
    img.save(salida, format="PNG", optimize=True)
    return salida.getvalue()


class ImagenFlexoEnMemoriaGateway:
    """Implementación en memoria de `ImagenFlexoGateway`."""

    def decodificar(self, datos: bytes) -> ImagenRGBA:
        return decodificar_a_imagen_rgba(datos)

    def codificar_png(self, imagen: ImagenRGBA) -> bytes:
        return codificar_png(imagen)
