# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_imagenes.py
"""Pruebas unitarias para procesamiento digital de imágenes y flexografía (Módulo 18)."""

from __future__ import annotations

import pytest
from src.domain.asistente.services.imagenes import (
    ImagenRGBA,
    a_luminancia,
    detectar_bordes_sobel,
    histograma_luminancia,
    realzar_contraste,
    simular_flexografia,
    suavizar_caja,
)


def _imagen_logo_dos_zonas() -> ImagenRGBA:
    ancho, alto = 16, 16
    pixeles = []
    for y in range(alto):
        for x in range(ancho):
            if 2 <= x <= 6 and 2 <= y <= 13:
                pixeles.append((20, 20, 20, 255))
            elif 9 <= x <= 13 and 2 <= y <= 13:
                pixeles.append((180, 30, 30, 255))
            else:
                pixeles.append((255, 255, 255, 0))
    return ImagenRGBA(ancho=ancho, alto=alto, pixeles=tuple(pixeles))


def test_primitivas_módulo_18() -> None:
    img = _imagen_logo_dos_zonas()
    grises = a_luminancia(img)
    assert len(grises) == 256
    hist = histograma_luminancia(grises, bins=8)
    assert sum(hist) == 256
    realzado = realzar_contraste(grises)
    assert min(realzado) == 0 and max(realzado) == 255
    suave = suavizar_caja(realzado, img.ancho, img.alto)
    assert len(suave) == 256
    bordes = detectar_bordes_sobel(suave, img.ancho, img.alto, umbral=60)
    assert any(bordes)


def test_simular_flexografia_1_y_2_colores() -> None:
    img = _imagen_logo_dos_zonas()
    sustrato = (182, 146, 102)
    tinta1 = (24, 24, 24)
    tinta2 = (184, 34, 34)

    res1, met1 = simular_flexografia(
        img,
        colores=1,
        lpi=65,
        angulos=(45.0,),
        tintas_rgb=(tinta1,),
        sustrato_rgb=sustrato,
    )
    assert res1.ancho == 16 and res1.alto == 16
    assert 0.0 < met1.cobertura_tinta_pct < 100.0
    assert met1.area_tinta_px > 0
    assert met1.perimetro_bordes_px > 0
    assert (sustrato[0], sustrato[1], sustrato[2], 255) in res1.pixeles

    res2, met2 = simular_flexografia(
        img,
        colores=2,
        lpi=55,
        angulos=(15.0, 75.0),
        tintas_rgb=(tinta1, tinta2),
        sustrato_rgb=sustrato,
    )
    assert met2.area_tinta_px > 0
    assert any(p[:3] == tinta1 for p in res2.pixeles)
    assert any(p[:3] == tinta2 for p in res2.pixeles)


def test_validaciones_de_borde() -> None:
    with pytest.raises(ValueError):
        ImagenRGBA(0, 10, ())
    with pytest.raises(ValueError):
        ImagenRGBA(2, 2, ((0, 0, 0, 255),))
    with pytest.raises(ValueError):
        histograma_luminancia([0, 10], bins=0)
    img = _imagen_logo_dos_zonas()
    with pytest.raises(ValueError):
        simular_flexografia(
            img,
            colores=3,
            lpi=65,
            angulos=(45.0,),
            tintas_rgb=((0, 0, 0),),
            sustrato_rgb=(255, 255, 255),
        )
    with pytest.raises(ValueError):
        simular_flexografia(
            img,
            colores=1,
            lpi=0,
            angulos=(45.0,),
            tintas_rgb=((0, 0, 0),),
            sustrato_rgb=(255, 255, 255),
        )
