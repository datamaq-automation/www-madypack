# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/imagenes.py
"""Procesamiento digital de imágenes y simulación flexográfica en Python puro (Módulo 18)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

RGB = tuple[int, int, int]
RGBA = tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class ImagenRGBA:
    """Matriz inmutable RGBA en orden fila por fila."""

    ancho: int
    alto: int
    pixeles: tuple[RGBA, ...]

    def __post_init__(self) -> None:
        if self.ancho <= 0 or self.alto <= 0:
            raise ValueError("Las dimensiones deben ser positivas")
        if len(self.pixeles) != self.ancho * self.alto:
            raise ValueError("Cantidad de píxeles inconsistente con ancho x alto")


@dataclass(frozen=True, slots=True)
class MetricasImagen:
    """Métricas extraídas de la imagen procesada (Módulo 18)."""

    histograma_8bins: tuple[int, ...]
    cobertura_tinta_pct: float
    area_tinta_px: int
    perimetro_bordes_px: int
    contraste_desv: float


def a_luminancia(imagen: ImagenRGBA) -> list[int]:
    """Convierte RGBA a luminancia 0..255 componiendo alfa sobre fondo blanco."""
    salida: list[int] = []
    for r, g, b, a in imagen.pixeles:
        lum = int(0.299 * r + 0.587 * g + 0.114 * b)
        alfa = a / 255.0
        salida.append(int(lum * alfa + 255.0 * (1.0 - alfa)))
    return salida


def histograma_luminancia(grises: Sequence[int], bins: int = 8) -> tuple[int, ...]:
    """Calcula el histograma cuantificado en `bins` intervalos."""
    if bins <= 0:
        raise ValueError("bins debe ser positivo")
    conteo = [0] * bins
    for v in grises:
        idx = min((max(0, min(255, v)) * bins) // 256, bins - 1)
        conteo[idx] += 1
    return tuple(conteo)


def realzar_contraste(grises: Sequence[int]) -> list[int]:
    """Expansión lineal de contraste (min-max) sobre escala de grises."""
    if not grises:
        return []
    minimo = min(grises)
    maximo = max(grises)
    rango = maximo - minimo
    if rango == 0:
        return list(grises)
    return [int((v - minimo) * 255 / rango) for v in grises]


def suavizar_caja(grises: Sequence[int], ancho: int, alto: int) -> list[int]:
    """Filtro promedio 3x3 para reducción de ruido."""
    salida = list(grises)
    for y in range(1, alto - 1):
        for x in range(1, ancho - 1):
            acum = 0
            for dy in (-1, 0, 1):
                fila = (y + dy) * ancho
                acum += grises[fila + x - 1] + grises[fila + x] + grises[fila + x + 1]
            salida[y * ancho + x] = acum // 9
    return salida


def detectar_bordes_sobel(
    grises: Sequence[int], ancho: int, alto: int, umbral: int = 80
) -> list[bool]:
    """Detecta bordes mediante gradiente discreto tipo Sobel."""
    bordes = [False] * (ancho * alto)
    for y in range(1, alto - 1):
        for x in range(1, ancho - 1):
            i = y * ancho + x
            gx = (
                -grises[i - ancho - 1]
                + grises[i - ancho + 1]
                - 2 * grises[i - 1]
                + 2 * grises[i + 1]
                - grises[i + ancho - 1]
                + grises[i + ancho + 1]
            )
            gy = (
                -grises[i - ancho - 1]
                - 2 * grises[i - ancho]
                - grises[i - ancho + 1]
                + grises[i + ancho - 1]
                + 2 * grises[i + ancho]
                + grises[i + ancho + 1]
            )
            if abs(gx) + abs(gy) >= umbral:
                bordes[i] = True
    return bordes


def _distancia_rgb(a: RGB, b: RGB) -> int:
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2


def _centroide_rgb(grupo: Sequence[RGB], respaldo: RGB) -> RGB:
    if not grupo:
        return respaldo
    n = len(grupo)
    return (
        sum(p[0] for p in grupo) // n,
        sum(p[1] for p in grupo) // n,
        sum(p[2] for p in grupo) // n,
    )


def _separar_dos_tintas(imagen: ImagenRGBA, mascara: Sequence[bool]) -> list[int]:
    """Asigna cada píxel activo al plano de tinta 0 o 1 mediante 2-means determinista."""
    activos = [(p[0], p[1], p[2]) for p, ok in zip(imagen.pixeles, mascara, strict=True) if ok]
    if not activos:
        return [-1] * len(mascara)
    c0 = min(activos, key=lambda c: c[0] + c[1] + c[2])
    c1 = max(activos, key=lambda c: c[0] + c[1] + c[2])
    for _ in range(4):
        g0 = [rgb for rgb in activos if _distancia_rgb(rgb, c0) <= _distancia_rgb(rgb, c1)]
        g1 = [rgb for rgb in activos if _distancia_rgb(rgb, c0) > _distancia_rgb(rgb, c1)]
        c0 = _centroide_rgb(g0, c0)
        c1 = _centroide_rgb(g1, c1)
    return [
        -1
        if not ok
        else (
            0
            if _distancia_rgb((p[0], p[1], p[2]), c0) <= _distancia_rgb((p[0], p[1], p[2]), c1)
            else 1
        )
        for p, ok in zip(imagen.pixeles, mascara, strict=True)
    ]


def _desviacion_contraste(grises: Sequence[int]) -> float:
    if not grises:
        return 0.0
    media = sum(grises) / len(grises)
    var = sum((g - media) ** 2 for g in grises) / len(grises)
    return round(math.sqrt(var), 2)


def _valor_trama(x: int, y: int, lpi: int, angulo_grados: float) -> float:
    periodo = max(3.0, 240.0 / max(lpi, 1))
    frec = (2.0 * math.pi) / periodo
    rad = math.radians(angulo_grados)
    u = x * math.cos(rad) + y * math.sin(rad)
    v = -x * math.sin(rad) + y * math.cos(rad)
    return 0.5 + 0.5 * math.cos(u * frec) * math.cos(v * frec)


def _componer_tramado(
    ancho: int,
    grises: Sequence[int],
    planos: Sequence[int],
    lpi: int,
    angulos: Sequence[float],
    tintas_rgb: Sequence[RGB],
    sustrato_rgb: RGB,
) -> tuple[list[RGBA], int]:
    fondo: RGBA = (sustrato_rgb[0], sustrato_rgb[1], sustrato_rgb[2], 255)
    salida: list[RGBA] = []
    area_tinta = 0
    for idx, plano in enumerate(planos):
        if plano < 0:
            salida.append(fondo)
            continue
        densidad = 1.0 - (grises[idx] / 255.0)
        umbral_trama = _valor_trama(idx % ancho, idx // ancho, lpi, angulos[plano])
        if densidad >= 0.85 or densidad >= umbral_trama * 0.85:
            tinta = tintas_rgb[plano]
            salida.append((tinta[0], tinta[1], tinta[2], 255))
            area_tinta += 1
        else:
            salida.append(fondo)
    return salida, area_tinta


def _validar_parametros_flexo(
    colores: int, lpi: int, angulos: Sequence[float], tintas_rgb: Sequence[RGB]
) -> None:
    if colores not in (1, 2):
        raise ValueError("colores debe ser 1 o 2")
    if len(angulos) < colores or len(tintas_rgb) < colores:
        raise ValueError("Faltan ángulos o tintas para la cantidad de colores indicada")
    if lpi <= 0:
        raise ValueError("lpi debe ser positivo")


def simular_flexografia(
    imagen: ImagenRGBA,
    *,
    colores: int,
    lpi: int,
    angulos: Sequence[float],
    tintas_rgb: Sequence[RGB],
    sustrato_rgb: RGB,
) -> tuple[ImagenRGBA, MetricasImagen]:
    """Simula separación flexográfica (1 o 2 tintas), tramado LPI y sustrato Kraft."""
    _validar_parametros_flexo(colores, lpi, angulos, tintas_rgb)
    grises = realzar_contraste(suavizar_caja(a_luminancia(imagen), imagen.ancho, imagen.alto))
    mascara = [(p[3] >= 64 and g < 235) for p, g in zip(imagen.pixeles, grises, strict=True)]
    planos = (
        [0 if ok else -1 for ok in mascara]
        if colores == 1
        else _separar_dos_tintas(imagen, mascara)
    )
    salida, area_tinta = _componer_tramado(
        imagen.ancho, grises, planos, lpi, angulos, tintas_rgb, sustrato_rgb
    )
    bordes = detectar_bordes_sobel(grises, imagen.ancho, imagen.alto)
    total = imagen.ancho * imagen.alto
    metricas = MetricasImagen(
        histograma_8bins=histograma_luminancia(grises),
        cobertura_tinta_pct=round((area_tinta * 100.0) / total, 2),
        area_tinta_px=area_tinta,
        perimetro_bordes_px=sum(1 for b in bordes if b),
        contraste_desv=_desviacion_contraste(grises),
    )
    return ImagenRGBA(imagen.ancho, imagen.alto, tuple(salida)), metricas
